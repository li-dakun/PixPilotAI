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

import contextlib
import os
import threading
from pathlib import Path

import numpy as np
from PIL import Image

# CLIP 预处理常量（与官方 preprocessor_config.json 一致）
_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
_STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
_INPUT = 224  # 默认输入边长；运行期按模型输入张量形状自动覆盖（B/32 与 L/14 均为 224，L/14-336 为 336）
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
        "a portrait photograph of an adult person",
        "a close-up portrait of an adult's face",
        "a studio headshot of an adult individual",
        "a fashion glamour portrait of an adult model in beautiful clothing",
        "a self portrait of a grown-up person in casual clothes",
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
        "a wedding photograph, a bride wearing a white wedding dress",
        "a bride in a bridal gown and veil holding a bouquet",
        "a bride and groom together at their wedding ceremony",
        "a groom in a suit and a bride in a white wedding gown",
        "a newlywed couple at a wedding, wedding photography",
        "a wedding ceremony with the bride, groom and guests",
    ],
    "儿童摄影": [
        "a photograph of a young child or toddler",
        "a portrait of a little kid under ten years old",
        "a photo of a baby or an infant",
        "a candid photo of a small child playing",
        "children photography of a young kid",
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
# 情绪 / 叙事 / 决定性瞬间「好/坏」锚点：用 CLIP 零样本相似度差给出真实分（与审美同机制）。
# 这是可本地运行的真实信号，而非 FER+/BLIP-2/InternVideo2（CPU 上对照片不可行）。
EMOTION_ANCHORS = {
    "good": [
        "a photo with strong joyful emotion and a genuine happy smile",
        "an emotionally expressive portrait full of warmth and feeling",
        "a heartfelt candid moment with real emotion on the face",
    ],
    "bad": [
        "an expressionless photo with a flat, blank, emotionless face",
        "a dull photo with no mood or feeling at all",
    ],
}
NARRATIVE_ANCHORS = {
    "good": [
        "a photograph that tells a story with rich context and a clear narrative",
        "a meaningful storytelling photo with strong sense of place and moment",
        "a documentary photo capturing a story unfolding",
    ],
    "bad": [
        "a random snapshot with no story or context",
        "a meaningless photo with nothing happening",
    ],
}
MOMENT_ANCHORS = {
    "good": [
        "a decisive moment captured at the perfect instant, peak action and peak expression",
        "a perfectly timed candid shot at the climax of the action",
        "the exact peak moment of a gesture, jump or expression",
    ],
    "bad": [
        "a badly timed photo, an awkward in-between frame, a missed moment",
        "a static lifeless photo with no decisive instant",
    ],
}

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
GENERIC_PERSON_CATEGORY = "人像摄影"  # 模糊人物照的安全默认
CHILD_CATEGORY = "儿童摄影"
# 成人/儿童易混：CLIP 常把「年轻成人写真」误判成儿童（两者相似度只差千分位）。
# 儿童门类必须明显超过人像（差值≥该边际）才采纳，否则回落人像。可由环境变量调。
CHILD_GUARD_MARGIN = float(os.environ.get("PIXPILOT_CHILD_GUARD_MARGIN", "0.03"))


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
        self._serialize = True  # 加载前默认串行；加载后仅 CoreML 需要（CPU/CUDA 的 Run 线程安全）
        self._sess = None
        self._bank: dict | None = None
        self._loaded = False
        self._error: str | None = None
        self._providers: list[str] = []
        self._input = _INPUT  # 运行期按视觉模型输入形状自动覆盖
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
                # 仅 CoreML 需要串行化；CPU / CUDA 上 onnxruntime 的 Run 线程安全，放开以提升多线程扫描吞吐。
                self._serialize = any("CoreML" in p for p in self._providers)
                # 自动识别输入/输出名（B/32=Qdrant、L/14=Xenova 命名不同），一套引擎两个模型通用
                in0 = self._sess.get_inputs()[0]
                self._in_name = in0.name
                # 输入边长按模型自适应：B/32、L/14 为 224，L/14-336 为 336；动态维(非整数)时回退默认。
                side = in0.shape[-1] if in0.shape else _INPUT
                self._input = int(side) if isinstance(side, int) and side > 0 else _INPUT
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
                # 情绪 / 叙事 / 瞬间锚点（旧 bank 无则为 None，对应方法返回 None 优雅降级）
                self._anchor = {}
                for key in ("emo", "narr", "moment"):
                    g, b = f"{key}_good", f"{key}_bad"
                    self._anchor[key] = (
                        (self._bank[g], self._bank[b]) if g in self._bank and b in self._bank else None
                    )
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
    def _preprocess(self, img: Image.Image) -> np.ndarray:
        side = getattr(self, "_input", _INPUT)
        im = img.convert("RGB")
        w, h = im.size
        scale = side / min(w, h)
        im = im.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.BICUBIC)
        w, h = im.size
        left, top = (w - side) // 2, (h - side) // 2
        im = im.crop((left, top, left + side, top + side))
        arr = np.asarray(im, dtype=np.float32) / 255.0
        arr = (arr - _MEAN) / _STD
        return arr.transpose(2, 0, 1)[None, :, :, :].astype(np.float32)

    def embed_image(self, img: Image.Image) -> np.ndarray | None:
        if not self.available():
            return None
        x = self._preprocess(img)
        ctx = self._run_lock if self._serialize else contextlib.nullcontext()
        with ctx:
            out = self._sess.run([self._out_name], {self._in_name: x})[0]
        return _l2(out[0].astype(np.float32))

    # ---- 1. 智能分类（零样本）----
    def classify(
        self, img: Image.Image, emb: np.ndarray | None = None, face_count: int = 0
    ) -> dict | None:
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
            # 人脸先验：真实检测到人脸（face_count>0）是强证据 —— 在「原始余弦相似度」空间比较
            # （softmax(×100) 过于尖锐，概率空间会把相近的相似度拉得很开，不适合做改判判据）：
            # 人物门类相似度只要落在赢家一个小边际内，就改判人物，专治「有人却被判进静物」。
            best_person_sim = max(float(sims[i]) for i in person_idx)
            if face_count > 0:
                if best_person_sim >= float(sims[idx]) - 0.06:
                    idx = best_person
            elif person_mass >= 0.40 and probs[best_person] >= probs[idx] - 0.15:
                idx = best_person
        # 儿童守卫：成人写真极易被误判成儿童（相似度仅差千分位）。儿童必须明显超过人像才采纳，
        # 否则回落人像——专治「成人写真被错归儿童」。真正的小孩照片儿童会明显胜出，不受影响。
        if self._cat_names[idx] == CHILD_CATEGORY:
            portrait = [i for i, n in enumerate(self._cat_names) if n == GENERIC_PERSON_CATEGORY]
            if portrait and float(sims[idx]) - float(sims[portrait[0]]) < CHILD_GUARD_MARGIN:
                idx = portrait[0]
        ranked = sorted(
            ((self._cat_names[i], float(probs[i])) for i in range(len(self._cat_names))),
            key=lambda kv: kv[1],
            reverse=True,
        )
        return {
            "category": self._cat_names[idx],
            "confidence": round(float(probs[idx]) * 100, 1),
            "person_mass": round(person_mass * 100, 1),
            "face_count": int(face_count),
            "top": ranked[:3],
        }

    # ---- 2. 深度评分用的真实信号 ----
    # 审美 / 专项映射常量：在 342 张真实测试照片上标定（raw 相似度差 → 0~100），
    # 使分布有区分度（优秀作品可上 90、平庸/劣质明显更低），同时为深度严格分档留出顶部空间。
    AES_CENTER, AES_K = 72.0, 850.0
    SPEC_CENTER, SPEC_K = 70.0, 450.0
    # 情绪 / 叙事 / 瞬间映射常量（好坏锚点相似度差 → 0~100）。锚点对均为两条均值，量纲与专项层接近。
    ANCHOR_CENTER, ANCHOR_K = 62.0, 520.0

    def _anchor_score(self, key: str, emb: np.ndarray) -> float | None:
        """通用「好/坏」锚点零样本评分：good/bad 锚点相似度差，标定到 0~100；锚点缺失返回 None。"""
        pair = getattr(self, "_anchor", {}).get(key)
        if pair is None:
            return None
        good = float(_l2(pair[0].mean(axis=0)) @ emb)
        bad = float(_l2(pair[1].mean(axis=0)) @ emb)
        return float(np.clip(self.ANCHOR_CENTER + (good - bad) * self.ANCHOR_K, 0.0, 100.0))

    def emotion(self, emb: np.ndarray) -> float | None:
        """情绪分：画面情绪/表情的丰沛度（CLIP 零样本）。"""
        return self._anchor_score("emo", emb)

    def narrative(self, emb: np.ndarray) -> float | None:
        """叙事分：画面的故事性/情境丰富度（CLIP 零样本）。"""
        return self._anchor_score("narr", emb)

    def moment(self, emb: np.ndarray) -> float | None:
        """决定性瞬间分：是否抓到峰值动作/表情的瞬间（CLIP 零样本）。"""
        return self._anchor_score("moment", emb)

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
    """用 CLIP 文本 ONNX 编码一批句子，返回 L2 归一化的投影 embedding。

    兼容两种导出格式（按模型实际 I/O 自动判别）：
      - HF transformers（Qdrant B/32）：输入 input_ids + attention_mask，输出 text_embeds（512 维）；
      - open_clip（Immich L/14）：单一整型输入 "text"（无 attention_mask，batch 固定为 1），
        输出投影 embedding（768 维）。batch 维固定时逐条推理再堆叠。
    分词统一截断/补齐到 77（CLIP 上下文长度）；超长时保留末位 eot，避免丢结束符。
    """
    inp = sess.get_inputs()[0]
    in_names = [i.name for i in sess.get_inputs()]
    in_dtype = np.int32 if "int32" in inp.type else np.int64
    out_name = next(
        (o.name for o in sess.get_outputs() if "embed" in o.name.lower()),
        sess.get_outputs()[0].name,
    )
    is_hf = "input_ids" in in_names
    batch_dim = inp.shape[0] if inp.shape else None
    fixed_batch1 = isinstance(batch_dim, int) and batch_dim == 1
    maxlen = 77
    ids_list, mask_list = [], []
    for t in texts:
        full = tok.encode(t).ids
        ids = full[:maxlen]
        if len(full) > maxlen and len(ids) > 0:
            ids[-1] = full[-1]  # 保留 eot 结束符
        mask = [1] * len(ids)
        ids = ids + [0] * (maxlen - len(ids))
        mask = mask + [0] * (maxlen - len(mask))
        ids_list.append(ids)
        mask_list.append(mask)

    def _feeds(ids_batch, mask_batch):
        if is_hf:  # HF transformers 格式
            return {
                "input_ids": np.array(ids_batch, dtype=in_dtype),
                "attention_mask": np.array(mask_batch, dtype=in_dtype),
            }
        return {in_names[0]: np.array(ids_batch, dtype=in_dtype)}  # open_clip 单输入

    if fixed_batch1:  # batch 维固定为 1：逐条推理再堆叠
        rows = [
            sess.run([out_name], _feeds([ids_list[i]], [mask_list[i]]))[0][0]
            for i in range(len(ids_list))
        ]
        out = np.stack(rows).astype(np.float32)
    else:
        out = sess.run([out_name], _feeds(ids_list, mask_list))[0].astype(np.float32)
    return _l2(out)


def build_text_bank(clip_dir: Path, model_label: str = MODEL_NAME) -> dict:
    """加载文本模型 + 分词器，将全部提示词编码并存为 text_embeddings.npz。
    model_label 写入 bank，运行期据此显示当前生效的模型（B/32 或 L/14）。
    维度由文本模型决定（B/32=512，L/14=768），视觉编码器须与之匹配同一投影空间。"""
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

    # 情绪 / 叙事 / 瞬间锚点（good/bad 各一组 embedding）
    anchors = {}
    for key, spec in (
        ("emo", EMOTION_ANCHORS),
        ("narr", NARRATIVE_ANCHORS),
        ("moment", MOMENT_ANCHORS),
    ):
        anchors[f"{key}_good"] = _encode_texts(sess, tok, spec["good"]).astype(np.float32)
        anchors[f"{key}_bad"] = _encode_texts(sess, tok, spec["bad"]).astype(np.float32)

    out_path = clip_dir / BANK_FILE
    np.savez(
        out_path,
        cat_names=np.array(cat_names),
        cat_emb=cat_emb.astype(np.float32),
        aes_emb=aes_emb.astype(np.float32),
        aes_levels=aes_levels,
        spec_good=spec_good.astype(np.float32),
        spec_bad=spec_bad.astype(np.float32),
        model=np.array(model_label),
        **anchors,
    )
    return {
        "categories": len(cat_names),
        "aesthetic_levels": len(aes_texts),
        "anchors": list(anchors.keys()),
        "path": str(out_path),
    }


if __name__ == "__main__":
    import sys

    target = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else (Path.home() / "Library/Application Support/PhotoMind AI/data/models/clip")
    )
    print("构建文本 embedding 银行:", target)
    print(build_text_bank(target))
