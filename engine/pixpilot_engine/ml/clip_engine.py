"""CLIP ViT-B/32 本地深度学习引擎（ONNX Runtime + CoreML，Apple Silicon GPU）。

用途：
  1. 智能分类——零样本场景识别（image embedding 与各场景文本 embedding 求余弦相似度，取最高）。
     这是「最佳智能分类模型」路线：不依赖文件名/EXIF，直接看画面语义，人像不会再被错判成风景。
  2. 深度模型评分——用 CLIP 真实推理产出审美分、各门类专项分、清晰/虚焦概率，
     让「开启深度模型」后的评分确实由神经网络得出，与纯算法明显不同且更严格。

设计：所有文本提示词的 embedding 由 build_text_bank() 一次性预计算并存为 text_embeddings.npz，
运行期只加载约 350MB 的视觉编码器即可，无需文本模型与分词器。
"""

from __future__ import annotations

import threading
from pathlib import Path

import numpy as np
from PIL import Image

# CLIP 预处理常量（与官方 preprocessor_config.json 一致）
_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
_STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
_INPUT = 224
LOGIT_SCALE = 100.0  # CLIP 训练用的 logit scale（exp(0.07^-1)≈100），用于分类置信度

VISION_FILE = "clip_visual.onnx"
TEXT_FILE = "clip_text.onnx"
BANK_FILE = "text_embeddings.npz"
TOKENIZER_FILE = "text_tokenizer.json"

MODEL_NAME = "CLIP ViT-B/32"

# ---- 提示词银行（唯一真源：构建文本 embedding 与运行期分类都以此为准）----
# 每个场景用多条英文模板做 prompt ensemble（取归一化后均值），比单句更稳。
CATEGORY_PROMPTS: dict[str, list[str]] = {
    "人像摄影": [
        "a portrait photograph of a person",
        "a close-up photo of a person's face",
        "a glamour fashion portrait of a person in beautiful clothing",
        "a photo of a woman or man posing for a portrait",
        "a headshot or self portrait of a person",
    ],
    "风景摄影": [
        "a landscape photograph of natural scenery",
        "a scenic photo of mountains, sea, lake or sky",
        "a wide nature landscape with no people",
        "a beautiful photo of the outdoors and nature",
        "a photo of a sunset or sunrise over nature",
    ],
    "花卉摄影": [
        "a close-up photograph of a flower",
        "a macro photo of a blooming flower",
        "a photo of a single flower blossom",
        "a botanical photo of colorful flowers",
        "a photo of a flowerbed full of flowers",
    ],
    "街拍摄影": [
        "a street photography shot of everyday city life",
        "a candid documentary photo taken on the street",
        "a photo of people walking in an urban environment",
        "a street scene with pedestrians and shops",
    ],
    "婚礼摄影": [
        "a wedding photo of a bride in a white wedding gown and a groom",
        "a married couple together at a western wedding ceremony",
        "a bride and groom at their wedding",
        "a wedding ceremony with the newlyweds and guests",
    ],
    "儿童摄影": [
        "a photograph of a young child",
        "a photo of a baby or a little kid",
        "a children photography portrait",
        "a candid photo of a child playing",
    ],
    "宠物摄影": [
        "a photograph of a pet animal",
        "a photo of a dog or a cat",
        "a cute photo of a pet",
        "an animal portrait of a dog or cat",
    ],
    "建筑摄影": [
        "an architecture photograph of a building",
        "a photo of modern architecture",
        "a photo of a building exterior or interior",
        "a photo of a city skyline with tall buildings",
    ],
    "产品摄影": [
        "a product photograph on a clean plain background",
        "a commercial studio photo of a single object",
        "a packshot of a product for an online shop",
        "a still life photo of jewelry, a watch or cosmetics",
    ],
    "美食摄影": [
        "a food photograph of a dish",
        "a photo of a delicious meal on a plate",
        "a close-up food photo of dessert, cake or drinks",
        "a appetizing photo of food",
    ],
    "体育摄影": [
        "a sports photograph of an athlete in action",
        "a photo of a sports competition or match",
        "an action photo of someone running or playing sport",
        "a dynamic sports moment photo",
    ],
}

# 审美阶梯：每条提示词配一个目标分；用 softmax 加权求期望分（平滑、单调）。
AESTHETIC_LADDER: list[tuple[str, float]] = [
    (
        "a stunning award-winning professional photograph with perfect composition, lighting and sharpness",
        96.0,
    ),
    ("a high quality, well composed and sharp photograph", 82.0),
    ("a good looking photo, pleasant but not outstanding", 66.0),
    ("an ordinary average snapshot", 52.0),
    ("a mediocre amateur photo with noticeable flaws", 38.0),
    ("a low quality photo that is blurry, badly exposed or poorly composed", 22.0),
    ("a very bad photo, out of focus and badly framed", 8.0),
]

# 各门类专项「好/坏」锚点，用相似度差给出真实专项分。
SPECIALIZED_PROMPTS: dict[str, dict[str, list[str]]] = {
    "人像摄影": {
        "good": [
            "a beautiful portrait with a sharp in-focus face, eyes open, flattering light and natural expression"
        ],
        "bad": ["a bad portrait with a blurry face, closed eyes, awkward expression or harsh lighting"],
    },
    "风景摄影": {
        "good": ["a breathtaking landscape with strong depth, dramatic light, clear sky and rich detail"],
        "bad": ["a dull flat landscape with a washed out blown-out sky and no sense of depth"],
    },
    "花卉摄影": {
        "good": ["a gorgeous sharp flower photo with vivid color, soft light and beautiful background blur"],
        "bad": ["a dull blurry flower photo with flat color and a messy distracting background"],
    },
    "街拍摄影": {
        "good": ["a compelling street photo capturing a decisive moment with strong storytelling"],
        "bad": ["a boring street snapshot with no subject, no moment and a cluttered frame"],
    },
    "婚礼摄影": {
        "good": ["an emotional wedding photo with genuine feeling, beautiful light and clear storytelling"],
        "bad": ["a flat wedding snapshot with no emotion, bad light and a messy background"],
    },
    "儿童摄影": {
        "good": ["an adorable sharp photo of a child with a lovely natural expression and bright colors"],
        "bad": ["a blurry photo of a child with a dull expression and bad framing"],
    },
    "宠物摄影": {
        "good": ["an adorable sharp photo of a pet with clear eyes and a charming pose"],
        "bad": ["a blurry photo of an animal with no clear eyes and bad framing"],
    },
    "建筑摄影": {
        "good": [
            "a striking architecture photo with clean lines, controlled perspective and strong geometry"
        ],
        "bad": ["an architecture photo with tilted lines, keystone distortion and a messy composition"],
    },
    "产品摄影": {
        "good": ["a clean commercial product photo with a sharp subject, even lighting and tidy background"],
        "bad": ["a sloppy product photo with a soft subject, harsh shadows and a distracting background"],
    },
    "美食摄影": {
        "good": ["a mouth-watering food photo with rich colors, soft light and appetizing texture"],
        "bad": ["an unappetizing food photo with dull colors, flat light and messy plating"],
    },
    "体育摄影": {
        "good": ["a powerful sports photo freezing a sharp peak-action moment with a clear subject"],
        "bad": ["a sports photo that misses the action with a blurry unclear subject"],
    },
}

# 人物主体优先（需求文档 V6.0：分类优先级「人物主体 > 动物 > 风景 …」）。
# 以「人物场景」的概率质量判断，避免有人的照片被判进产品/宠物等静物门类。
PERSON_CATEGORIES = ("人像摄影", "婚礼摄影", "儿童摄影", "街拍摄影")


def _softmax(x: np.ndarray, scale: float = 1.0) -> np.ndarray:
    z = x * scale
    z = z - z.max()
    e = np.exp(z)
    return e / (e.sum() + 1e-9)


def _l2(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / (n + 1e-9)


def _make_session(path, providers):
    """创建 ONNX 会话；fp16 模型(如 L/14)默认图优化会触发融合报错，失败则关掉图优化重试。"""
    import onnxruntime as ort

    try:
        return ort.InferenceSession(str(path), providers=providers)
    except Exception:
        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
        return ort.InferenceSession(str(path), sess_options=so, providers=providers)


class CLIPEngine:
    """运行期只用视觉编码器 + 预计算文本 embedding 银行。线程安全惰性加载。"""

    def __init__(self, clip_dir: Path):
        self.dir = Path(clip_dir)
        self._lock = threading.Lock()
        self._run_lock = threading.Lock()  # CoreML 推理串行化（扫描多线程下更稳）
        self._sess = None
        self._bank: dict | None = None
        self._loaded = False
        self._error: str | None = None
        self._providers: list[str] = []
        self.model_label = MODEL_NAME
        self.aes_center, self.aes_k = self.AES_CENTER, self.AES_K
        self.spec_center, self.spec_k = self.SPEC_CENTER, self.SPEC_K

    # ---- 可用性 ----
    def files_ready(self) -> bool:
        return (self.dir / VISION_FILE).exists() and (self.dir / BANK_FILE).exists()

    def available(self) -> bool:
        if not self.files_ready():
            return False
        return self._ensure_loaded()

    def provider_label(self) -> str:
        if any("CoreML" in p for p in self._providers):
            return "CoreML (Apple GPU)"
        if any("CUDA" in p for p in self._providers):
            return "CUDA"
        return "CPU" if self._providers else "未加载"

    def _ensure_loaded(self) -> bool:
        if self._loaded:
            return self._sess is not None and self._bank is not None
        with self._lock:
            if self._loaded:
                return self._sess is not None and self._bank is not None
            self._loaded = True
            try:
                import onnxruntime as ort

                providers = [
                    p
                    for p in ("CoreMLExecutionProvider", "CUDAExecutionProvider", "CPUExecutionProvider")
                    if p in ort.get_available_providers()
                ] or None
                self._sess = _make_session(self.dir / VISION_FILE, providers)
                self._providers = self._sess.get_providers()
                # 自动识别输入/输出名（B/32=Qdrant、L/14=Xenova 命名不同），一套引擎两个模型通用
                self._in_name = self._sess.get_inputs()[0].name
                outs = self._sess.get_outputs()
                emb_outs = [o.name for o in outs if "embed" in o.name.lower()]
                self._out_name = emb_outs[0] if emb_outs else outs[0].name
                data = np.load(self.dir / BANK_FILE, allow_pickle=True)
                self._bank = {k: data[k] for k in data.files}
                self._cat_names = [str(x) for x in self._bank["cat_names"]]
                # 审美好/坏锚点：审美阶梯顶端两档 vs 末端两档（相似度差给出有区分度的审美分）
                aes = self._bank["aes_emb"]
                self._aes_good = _l2(aes[:2].mean(axis=0))
                self._aes_bad = _l2(aes[-2:].mean(axis=0))
                # 每模型标定：B/32 用类默认；L/14 等模型把标定常量存进 bank，按 bank 读
                self.aes_center = (
                    float(self._bank["aes_center"]) if "aes_center" in self._bank else self.AES_CENTER
                )
                self.aes_k = float(self._bank["aes_k"]) if "aes_k" in self._bank else self.AES_K
                self.spec_center = (
                    float(self._bank["spec_center"]) if "spec_center" in self._bank else self.SPEC_CENTER
                )
                self.spec_k = float(self._bank["spec_k"]) if "spec_k" in self._bank else self.SPEC_K
                self.model_label = str(self._bank["model"]) if "model" in self._bank else MODEL_NAME
                print(
                    f"[clip] 已加载 {self.model_label} · {self.provider_label()} · "
                    f"{len(self._cat_names)} 类场景",
                    flush=True,
                )
            except Exception as e:  # 加载失败 → 整体降级回纯算法
                self._error = f"CLIP 加载失败: {e}"
                self._sess = None
                self._bank = None
                print(f"[clip] {self._error}", flush=True)
        return self._sess is not None and self._bank is not None

    # ---- 预处理 + 图像 embedding ----
    @staticmethod
    def _preprocess(img: Image.Image) -> np.ndarray:
        im = img.convert("RGB")
        w, h = im.size
        scale = _INPUT / min(w, h)
        im = im.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.BICUBIC)
        w, h = im.size
        left, top = (w - _INPUT) // 2, (h - _INPUT) // 2
        im = im.crop((left, top, left + _INPUT, top + _INPUT))
        arr = np.asarray(im, dtype=np.float32) / 255.0
        arr = (arr - _MEAN) / _STD
        return arr.transpose(2, 0, 1)[None, :, :, :].astype(np.float32)

    def embed_image(self, img: Image.Image) -> np.ndarray | None:
        if not self.available():
            return None
        x = self._preprocess(img)
        with self._run_lock:
            out = self._sess.run([self._out_name], {self._in_name: x})[0]
        return _l2(out[0].astype(np.float32))

    # ---- 1. 智能分类（零样本）----
    def classify(self, img: Image.Image, emb: np.ndarray | None = None) -> dict | None:
        if not self.available():
            return None
        if emb is None:
            emb = self.embed_image(img)
        if emb is None:
            return None
        sims = self._bank["cat_emb"] @ emb  # 余弦相似度
        probs = _softmax(sims, LOGIT_SCALE)
        idx = int(np.argmax(sims))
        # 人物主体优先（需求文档 V6.0）：用 CLIP 自身已校准的类别概率分布判断，
        # 而非跨提示词的不可比相似度。画面人物概率质量高、且某人物场景紧随赢家时改判为人物场景，
        # 专治「有人的照片被判进产品/宠物等静物门类」。对纯花卉/风景/建筑无影响（人物质量≈0）。
        person_idx = [i for i, n in enumerate(self._cat_names) if n in PERSON_CATEGORIES]
        person_mass = float(sum(probs[i] for i in person_idx))
        if self._cat_names[idx] not in PERSON_CATEGORIES and person_idx:
            best_person = max(person_idx, key=lambda i: probs[i])
            if person_mass >= 0.40 and probs[best_person] >= probs[idx] - 0.15:
                idx = best_person
        ranked = sorted(
            ((self._cat_names[i], float(probs[i])) for i in range(len(self._cat_names))),
            key=lambda kv: kv[1],
            reverse=True,
        )
        return {
            "category": self._cat_names[idx],
            "confidence": round(float(probs[idx]) * 100, 1),
            "person_mass": round(person_mass * 100, 1),
            "top": ranked[:3],
        }

    # ---- 2. 深度评分用的真实信号 ----
    # 审美 / 专项映射常量：在 342 张真实测试照片上标定（raw 相似度差 → 0~100），
    # 使分布有区分度（优秀作品可上 90、平庸/劣质明显更低），同时为深度严格分档留出顶部空间。
    AES_CENTER, AES_K = 72.0, 850.0
    SPEC_CENTER, SPEC_K = 70.0, 450.0

    def aesthetic(self, emb: np.ndarray) -> float:
        """审美分：image 与「优秀作品」「劣质照片」两组锚点的相似度差，标定到 0~100。
        CLIP 审美对业余/随手拍打分更低，因此开启深度模型后综合分更严格、更有区分度。"""
        good = float(self._aes_good @ emb)
        bad = float(self._aes_bad @ emb)
        return float(np.clip(self.aes_center + (good - bad) * self.aes_k, 0.0, 100.0))

    def specialized(self, category: str, emb: np.ndarray) -> float | None:
        """门类专项分：该门类「好/坏」锚点相似度差，标定到 0~100。"""
        names = self._cat_names
        if category not in names:
            return None
        i = names.index(category)
        good = float(self._bank["spec_good"][i] @ emb)
        bad = float(self._bank["spec_bad"][i] @ emb)
        return float(np.clip(self.spec_center + (good - bad) * self.spec_k, 0.0, 100.0))

    def error(self) -> str | None:
        return self._error


# ---------------- 一次性构建文本 embedding 银行 ----------------
def _encode_texts(sess, tok, texts: list[str]) -> np.ndarray:
    """用 CLIP 文本 ONNX 编码一批句子，返回 L2 归一化的 (N,512)。"""
    ids_list, mask_list = [], []
    maxlen = 77
    for t in texts:
        enc = tok.encode(t)
        ids = enc.ids[:maxlen]
        mask = [1] * len(ids)
        ids += [0] * (maxlen - len(ids))
        mask += [0] * (maxlen - len(mask))
        ids_list.append(ids)
        mask_list.append(mask)
    feeds = {
        "input_ids": np.array(ids_list, dtype=np.int64),
        "attention_mask": np.array(mask_list, dtype=np.int64),
    }
    out = sess.run(["text_embeds"], feeds)[0].astype(np.float32)
    return _l2(out)


def build_text_bank(clip_dir: Path) -> dict:
    """加载文本模型 + 分词器，将全部提示词编码并存为 text_embeddings.npz。"""
    import onnxruntime as ort
    from tokenizers import Tokenizer

    clip_dir = Path(clip_dir)
    sess = ort.InferenceSession(str(clip_dir / TEXT_FILE), providers=["CPUExecutionProvider"])
    tok = Tokenizer.from_file(str(clip_dir / TOKENIZER_FILE))

    cat_names = list(CATEGORY_PROMPTS.keys())
    cat_emb = np.stack(
        [_l2(_encode_texts(sess, tok, prompts).mean(axis=0)) for prompts in CATEGORY_PROMPTS.values()]
    )

    aes_texts = [p for p, _ in AESTHETIC_LADDER]
    aes_levels = np.array([lv for _, lv in AESTHETIC_LADDER], dtype=np.float32)
    aes_emb = _encode_texts(sess, tok, aes_texts)

    spec_good = np.stack(
        [_l2(_encode_texts(sess, tok, SPECIALIZED_PROMPTS[c]["good"]).mean(axis=0)) for c in cat_names]
    )
    spec_bad = np.stack(
        [_l2(_encode_texts(sess, tok, SPECIALIZED_PROMPTS[c]["bad"]).mean(axis=0)) for c in cat_names]
    )

    out_path = clip_dir / BANK_FILE
    np.savez(
        out_path,
        cat_names=np.array(cat_names),
        cat_emb=cat_emb.astype(np.float32),
        aes_emb=aes_emb.astype(np.float32),
        aes_levels=aes_levels,
        spec_good=spec_good.astype(np.float32),
        spec_bad=spec_bad.astype(np.float32),
        model=np.array(MODEL_NAME),
    )
    return {"categories": len(cat_names), "aesthetic_levels": len(aes_texts), "path": str(out_path)}


if __name__ == "__main__":
    import sys

    target = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else (Path.home() / "Library/Application Support/PhotoMind AI/data/models/clip")
    )
    print("构建文本 embedding 银行:", target)
    print(build_text_bank(target))
