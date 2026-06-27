"""深度模型接入框架（按《基于深度学习与多模态大模型需求》文档）。

设计目标：为文档里的 8 个推理模型预留标准接入槽位，当前纯算法引擎运行，
等在可联网 + GPU 的环境放入模型权重后即自动启用，无需改前端与数据库。

约定：把模型权重放到 <data_dir>/models/<weights_file>，重启 sidecar 即自动检测启用。
每个适配器实现 _load()（加载模型）与 _infer()（推理→标准输出）。
权重缺失或加载失败时自动降级为「待接入」，评分回退到 scoring.py 的纯算法实现。
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen

from ..domain import preference
from .clip_engine import BANK_FILE, MODEL_NAME, VISION_FILE, CLIPEngine, build_text_bank
from .face_engine import FaceEngine
from .object_engine import ObjectEngine

MODEL_WEIGHT_DEFAULTS = {
    "technical": 10,
    "aesthetic": 18,
    "composition": 16,
    "semantic": 18,
    "face": 14,
    "emotion": 8,
    "narrative": 10,
    "moment": 6,
}

# 可插拔模型包：基础版内置轻量模型，Pro 版下载增强模型包。
_IF = "https://huggingface.co/public-data/insightface/resolve/main/models/buffalo_l"
_CLIP_V = "https://huggingface.co/Qdrant/clip-ViT-B-32-vision/resolve/main/model.onnx"
# B/32 文本编码器 + 分词器：用于本地构建文本特征库（text_embeddings.npz）。
# 基础包必须带上它们，否则 npz 永远建不出来、CLIP 无法 available（这是历史结构性缺口）。
_CLIP_T = "https://huggingface.co/Qdrant/clip-ViT-B-32-text/resolve/main/model.onnx"
_CLIP_TOK = "https://huggingface.co/Qdrant/clip-ViT-B-32-text/resolve/main/tokenizer.json"
_YOLO = "https://huggingface.co/onnx-community/yolov10n/resolve/main/onnx/model.onnx"
_HF_MIRROR = os.environ.get("PHOTOMIND_HF_MIRROR", "https://hf-mirror.com").rstrip("/")

# 分层依据：按模型体量 / 能力划分，两个包都纯 CPU 即可运行（有 GPU 时自动走 CoreML/CUDA 加速）。
# - 基础版（basic）：轻量 InsightFace 模型（检测 / 闭眼 / 识别 / 性别年龄），开箱即用。
# - Pro 增强版（pro）：较重的 CLIP / YOLOv10（场景/美学/多模态评分 + 目标检测）；CPU 可跑、GPU 更快。
MODEL_PACKS = {
    "basic": {
        "name": "基础版",
        "tier": "basic",
        "desc": "纯 CPU 运行、无需 GPU，开箱即用：人脸检测 + 闭眼检测 + 人脸识别/聚类/主角 + 性别年龄",
        "capabilities": [
            "人脸检测",
            "闭眼检测",
            "人脸识别",
            "人脸聚类",
            "主角识别",
            "性别年龄",
        ],
        "files": [
            {
                "path": "face/det_10g.onnx",
                "label": "SCRFD 人脸检测",
                "url": _IF + "/det_10g.onnx",
                "size": 16923827,
            },
            {
                "path": "face/2d106det.onnx",
                "label": "106 关键点（闭眼）",
                "url": _IF + "/2d106det.onnx",
                "size": 5030888,
            },
            {
                "path": "face/w600k_r50.onnx",
                "label": "ArcFace 人脸识别",
                "url": _IF + "/w600k_r50.onnx",
                "size": 174383860,
            },
            {
                "path": "face/genderage.onnx",
                "label": "性别 / 年龄",
                "url": _IF + "/genderage.onnx",
                "size": 1322532,
            },
        ],
    },
    "pro": {
        "name": "Pro 增强版",
        "tier": "pro",
        "desc": "CPU 即可运行（GPU 自动加速）：CLIP 场景/美学/多模态深度评分 + YOLOv10 目标检测 / 背景杂乱检测",
        "capabilities": [
            "场景识别",
            "多模态识别",
            "图像编码 / 特征提取",
            "美学评分",
            "目标检测",
            "背景杂乱检测",
        ],
        "files": [
            {
                "path": "clip/clip_visual.onnx",
                "label": "CLIP ViT-B/32 视觉编码器",
                "url": _CLIP_V,
                "size": 351686194,
            },
            {"path": "clip/clip_text.onnx", "label": "CLIP ViT-B/32 文本编码器", "url": _CLIP_T},
            {"path": "clip/text_tokenizer.json", "label": "CLIP ViT-B/32 分词器", "url": _CLIP_TOK},
            {"path": "clip/text_embeddings.npz", "label": "CLIP 文本特征库（本地生成）", "built": True},
            {"path": "object/yolov10n.onnx", "label": "YOLOv10 目标检测", "url": _YOLO, "size": 9386116},
            # 注：ViT-L/14 高精度分类为「放入即启用」——引擎在 _clip_dir() 检测到 models/clip_l14/ 下
            # 同空间的视觉/文本/分词器后会自动构建特征库并切换（见 _build_clip_bank）。当前没有与本引擎
            # encode 路径直接兼容的 L/14 ONNX 免费直链（Qdrant 仅 B/32；Immich 的 L/14 为 open_clip 格式，
            # I/O 与分词不同，需适配 encode 后才能接），故暂不做自动下载，避免下了 1.7GB 却构建失败。
        ],
    },
}

# 深度模型能力矩阵（诚实标注：已启用 / 下载 Pro 后启用 / 规划接入中），对应用户要求的能力清单。
CAPABILITIES = [
    # CLIP（CoreML/CUDA → GPU）能力归 Pro 增强版。
    {"key": "scene", "label": "场景识别", "model": "CLIP ViT-B/32", "pack": "pro"},
    {"key": "multimodal", "label": "多模态识别", "model": "CLIP ViT-B/32", "pack": "pro"},
    {"key": "encode", "label": "图像编码 / 特征提取", "model": "CLIP ViT-B/32", "pack": "pro"},
    {"key": "aesthetic", "label": "美学评分", "model": "CLIP 零样本", "pack": "pro"},
    # InsightFace（强制 CPU）能力归基础版。
    {"key": "face_detect", "label": "人脸检测", "model": "InsightFace SCRFD", "pack": "basic"},
    {"key": "closed_eye", "label": "闭眼检测", "model": "106 关键点 EAR", "pack": "basic"},
    {"key": "object", "label": "目标检测", "model": "YOLOv10n", "pack": "pro"},
    {"key": "clutter", "label": "背景杂乱检测", "model": "YOLOv10n 目标统计", "pack": "pro"},
    {"key": "face_rec", "label": "人脸识别 / 聚类 / 主角", "model": "ArcFace w600k", "pack": "basic"},
    {"key": "genderage", "label": "性别 / 年龄", "model": "genderage", "pack": "basic"},
    {
        "key": "highres",
        "label": "高精度分类(ViT-L/14)",
        "model": "CLIP ViT-L/14",
        "pack": "pro",
        "planned": True,
        "note": "引擎已支持放入即启用：在 models/clip_l14/ 放同空间的视觉/文本/分词器即自动切换。"
        "暂无与本引擎直接兼容的免费直链（Immich 为 open_clip 格式需适配），故未做自动下载。",
    },
    {
        "key": "composition",
        "label": "构图分析",
        "model": "显著性多指标算法",
        "pack": "basic",
        "note": "已接入综合分：主体/平衡/引导线/留白/层次的真实显著性分析（非 DINOv2，后者需再训回归头）",
    },
    {
        "key": "technical",
        "label": "技术评分",
        "model": "多指标质量算法",
        "pack": "basic",
        "note": "已接入综合分：清晰/曝光/噪点/动态范围/色彩/白平衡多指标真实评估（MUSIQ 官方无 ONNX）",
    },
    {
        "key": "emotion",
        "label": "情绪识别",
        "model": "CLIP 零样本情绪锚点",
        "pack": "pro",
        "note": "开启深度模型后接入综合分：CLIP 对情绪/表情丰沛度的零样本评估（CLIP 属 Pro 增强版，CPU 可跑、GPU 自动加速）",
    },
    {
        "key": "narrative",
        "label": "叙事评分",
        "model": "CLIP 零样本叙事锚点",
        "pack": "pro",
        "note": "开启深度模型后接入综合分：CLIP 对故事性/情境的零样本评分（CLIP 属 Pro 增强版，CPU 可跑、GPU 自动加速）",
    },
    {
        "key": "moment",
        "label": "决定性瞬间",
        "model": "CLIP 零样本瞬间锚点 + 人脸睁闭眼",
        "pack": "pro",
        "note": "开启深度模型后接入综合分：CLIP 对峰值动作/表情的零样本评分，并按人脸睁闭眼修正（CLIP 属 Pro 增强版，CPU 可跑、GPU 自动加速）",
    },
]


def _download_urls(url: str) -> list[str]:
    """Return download sources in preferred order, with a domestic HF mirror first."""
    urls = []
    parsed = urlsplit(url)
    if parsed.netloc == "huggingface.co" and _HF_MIRROR:
        mirror = urlsplit(_HF_MIRROR)
        urls.append(
            urlunsplit((mirror.scheme or "https", mirror.netloc, parsed.path, parsed.query, parsed.fragment))
        )
    urls.append(url)
    return list(dict.fromkeys(urls))


def _expected_size_ok(path: Path, expected_size: int | None) -> bool:
    if not path.exists() or path.stat().st_size <= 0:
        return False
    return expected_size is None or path.stat().st_size >= expected_size


def _download_with_urllib(url: str, tmp: Path, expected_size: int | None) -> str | None:
    headers = {"User-Agent": "PhotoMindAI/0.1 model-downloader"}
    start = tmp.stat().st_size if tmp.exists() else 0
    if start > 0:
        headers["Range"] = f"bytes={start}-"
    req = Request(url, headers=headers)
    try:
        with urlopen(req, timeout=45) as res:
            mode = "ab" if start and getattr(res, "status", 200) == 206 else "wb"
            with tmp.open(mode) as fh:
                while True:
                    chunk = res.read(1024 * 1024)
                    if not chunk:
                        break
                    fh.write(chunk)
    except URLError as e:
        return str(getattr(e, "reason", e))[:240]
    except Exception as e:
        return str(e)[:240]
    if not _expected_size_ok(tmp, expected_size):
        got = tmp.stat().st_size if tmp.exists() else 0
        return f"文件不完整: {got}/{expected_size or 'unknown'} bytes"
    return None


def _download_file(url: str, tmp: Path, expected_size: int | None) -> str | None:
    """Download with curl first, then urllib. Keeps .part files for resumable retry."""
    errors = []
    for candidate in _download_urls(url):
        source = urlsplit(candidate).netloc
        if _expected_size_ok(tmp, expected_size):
            return None

        curl = shutil.which("curl")
        if curl:
            cmd = [
                curl,
                "-L",
                "--fail",
                "--http1.1",
                "--retry",
                "5",
                "--retry-delay",
                "2",
                "--retry-connrefused",
                "--connect-timeout",
                "45",
                "--speed-time",
                "90",
                "--speed-limit",
                "1024",
                "--max-time",
                "1800",
                "-C",
                "-",
                candidate,
                "-o",
                str(tmp),
            ]
            r = subprocess.run(cmd, capture_output=True)
            if r.returncode == 0 and _expected_size_ok(tmp, expected_size):
                return None
            if r.returncode == 33 and _expected_size_ok(tmp, expected_size):
                return None
            msg = r.stderr.decode("utf-8", "ignore").strip()[:240] or f"curl 退出码 {r.returncode}"
            errors.append(f"{source}: {msg}")

        py_error = _download_with_urllib(candidate, tmp, expected_size)
        if py_error is None:
            return None
        errors.append(f"{source}/urllib: {py_error}")

    return "；".join(errors[-4:]) or "下载失败"


def detect_gpu() -> dict:
    """检测当前机器是否具备可用于深度模型推理的 GPU 模式。"""
    hardware: list[str] = []
    providers: list[str] = []
    notes: list[str] = []

    system = platform.system()
    machine = platform.machine()
    if system == "Darwin" and machine in ("arm64", "aarch64"):
        hardware.append("Apple Silicon GPU")
        notes.append("检测到 Apple Silicon，需 CoreMLExecutionProvider 或 PyTorch MPS 才能用于推理。")

    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], timeout=2
            )
            names = [line.strip() for line in out.decode("utf-8", "ignore").splitlines() if line.strip()]
            hardware.extend(names or ["NVIDIA GPU"])
        except Exception:
            hardware.append("NVIDIA GPU")

    try:
        import onnxruntime as ort

        ort_providers = ort.get_available_providers()
        for p in (
            "CUDAExecutionProvider",
            "CoreMLExecutionProvider",
            "DmlExecutionProvider",
            "ROCMExecutionProvider",
        ):
            if p in ort_providers:
                providers.append(p)
        if not providers and "CPUExecutionProvider" in ort_providers:
            notes.append("onnxruntime 当前仅有 CPUExecutionProvider。")
    except Exception as e:
        notes.append(f"未安装可用 onnxruntime GPU 运行时：{e}")

    try:
        import torch

        if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            providers.append("PyTorch MPS")
        if torch.cuda.is_available():
            providers.append("PyTorch CUDA")
            if not hardware:
                hardware.append(torch.cuda.get_device_name(0))
    except Exception as e:
        notes.append(f"未安装可用 PyTorch GPU 运行时：{e}")

    try:
        import mlx.core as mx

        _ = mx.array([1.0]) + 1.0
        providers.append("MLX Metal")
    except Exception as e:
        notes.append(f"未安装可用 MLX Metal 运行时：{e}")

    supported = bool(providers)
    if not supported and not notes:
        notes.append("未检测到可用 GPU 推理运行时。")

    return {
        "supported": supported,
        "hardware": list(dict.fromkeys(hardware)),
        "providers": list(dict.fromkeys(providers)),
        "message": "GPU 深度模型模式可用" if supported else "当前电脑未检测到可用 GPU 深度模型模式",
        "notes": notes,
    }


def create_onnx_session(path: Path):
    import onnxruntime as ort

    available = ort.get_available_providers()
    preferred = [
        "CoreMLExecutionProvider",
        "CUDAExecutionProvider",
        "DmlExecutionProvider",
        "ROCMExecutionProvider",
        "CPUExecutionProvider",
    ]
    providers = [p for p in preferred if p in available]
    return ort.InferenceSession(str(path), providers=providers or None)


class ModelAdapter:
    """模型适配器基类：统一封装「8 个深度推理槽位」的真实推理。

    每个适配器把文档里的重模型映射到本地真正可跑的等价实现（CLIP 零样本 / InsightFace /
    多指标算法 / LAION 美学头），对外提供一致的 `infer(img, context)` 接口，
    并被评分流水线（scoring._apply_deep_models）实际调用与消费。
    `context` 可携带已算好的中间结果（emb / category / technical / composition / face_info），
    适配器优先复用，避免重复计算。"""

    name = "base"
    doc_model = ""  # 文档中的原版重模型名
    impl = ""  # 本地实际运行的等价实现
    target = ""  # 对应评分维度 / 能力
    runtime = ""  # 运行依赖
    note = ""  # 说明

    def __init__(self, models_dir: Path, registry: "ModelRegistry" = None):
        self.models_dir = Path(models_dir)
        self.registry = registry
        self._error: str | None = None

    # ---- 可用性：默认按对应引擎是否就绪，由子类覆盖 ----
    def available(self) -> bool:
        return False

    def loaded(self) -> bool:
        return self.available()

    def _embedding(self, img, context: dict):
        """取 CLIP image embedding：优先复用 context["emb"]，否则现算。"""
        emb = context.get("emb") if context else None
        if emb is not None:
            return emb
        clip = getattr(self.registry, "clip", None)
        if clip is not None and clip.available() and img is not None:
            return clip.embed_image(img)
        return None

    def infer(self, img, context: dict | None = None) -> dict | None:
        """真实推理；引擎未就绪或失败时返回 None（调用方降级，不伪造结果）。"""
        if not self.available():
            return None
        try:
            return self._infer(img, context or {})
        except Exception as e:  # noqa: BLE001
            self._error = f"推理失败: {e}"
            return None

    def _infer(self, img, context: dict) -> dict | None:
        raise NotImplementedError

    def status(self) -> dict:
        return {
            "name": self.name,
            "doc_model": self.doc_model,
            "impl": self.impl,
            "target": self.target,
            "runtime": self.runtime,
            "available": self.available(),
            "loaded": self.loaded(),
            "error": self._error,
            "note": self.note,
        }


class TechnicalModel(ModelAdapter):
    name = "technical"
    doc_model = "MUSIQ"
    impl = "多指标质量算法"
    target = "技术质量（清晰/噪点/曝光/动态范围/色彩/白平衡）"
    runtime = "numpy"
    note = "MUSIQ 官方无 ONNX；以多指标真实算法等价评估技术质量（清晰/曝光/噪点/动态范围/色彩/白平衡）。"

    def available(self) -> bool:
        return True  # 纯算法，始终可用

    def _infer(self, img, context):
        tech = context.get("technical") if context else None
        if tech is None:
            from ..domain.scoring import technical_for_image

            tech = technical_for_image(img)
        return {"score": float(tech["score"]), "detail": tech, "source": self.impl}


class AestheticModel(ModelAdapter):
    name = "aesthetic"
    doc_model = "LAION Aesthetic Predictor"
    impl = "LAION 美学回归头 / CLIP 零样本审美"
    target = "审美质量（艺术感/电影感/色彩协调/高级感）"
    runtime = "numpy + CLIP 特征"
    note = (
        "跑在 CLIP image embedding 上的小回归头（放入 models/aesthetic/ 权重即启用，"
        "维度需与当前 CLIP 一致：B/32=512、L/14=768）；未放权重时用 CLIP 零样本审美（仍是真实推理）。"
    )

    def __init__(self, models_dir, registry=None):
        super().__init__(models_dir, registry)
        self._mlp = None
        self._mlp_tried = False

    def _ensure_mlp(self):
        if self._mlp_tried:
            return self._mlp
        self._mlp_tried = True
        from .aesthetic_mlp import load_aesthetic_mlp

        adir = self.registry._model_dir("aesthetic") if self.registry else self.models_dir / "aesthetic"
        for fname in ("aesthetic_mlp.npz", "aesthetic.npz", "aesthetic.pth", "aesthetic.pt"):
            cand = adir / fname
            if cand.exists():
                self._mlp = load_aesthetic_mlp(cand)
                if self._mlp is not None:
                    print(f"[aesthetic] 已加载 LAION 美学回归头 ({self._mlp.in_dim}维) @ {cand}", flush=True)
                break
        return self._mlp

    def available(self) -> bool:
        return bool(self.registry and self.registry.clip_ready())

    def _infer(self, img, context):
        clip = self.registry.clip
        emb = self._embedding(img, context)
        if emb is None:
            return None
        mlp = self._ensure_mlp()
        if mlp is not None and mlp.in_dim == int(emb.shape[-1]):
            return {"score": round(mlp.score(emb), 1), "source": "LAION 美学回归头", "real_model": True}
        return {
            "score": round(float(clip.aesthetic(emb)), 1),
            "source": f"{getattr(clip, 'model_label', 'CLIP')} 零样本审美",
            "real_model": False,
        }


class CompositionModel(ModelAdapter):
    name = "composition"
    doc_model = "DINOv2"
    impl = "显著性多指标算法"
    target = "构图质量（主体/平衡/引导线/留白/层次）"
    runtime = "numpy"
    note = "DINOv2 仅出特征、缺训练好的构图回归头；以显著性多指标真实算法等价评估构图。"

    def available(self) -> bool:
        return True

    def _infer(self, img, context):
        comp = context.get("composition") if context else None
        if comp is None:
            from ..domain.scoring import composition_for_image

            comp = composition_for_image(img)
        return {"score": float(comp["score"]), "detail": comp, "source": self.impl}


class SemanticModel(ModelAdapter):
    name = "semantic"
    doc_model = "CLIP"
    impl = "CLIP 零样本场景识别"
    target = "场景分类 / 语义 / 风格识别 / 偏好学习"
    runtime = "onnxruntime (CoreML/CUDA)"
    note = "CLIP 视觉编码器 + 零样本场景库，产出场景类别与 image embedding，供分类与偏好学习。"

    def available(self) -> bool:
        return bool(self.registry and self.registry.clip_ready())

    def _infer(self, img, context):
        clip = self.registry.clip
        emb = self._embedding(img, context)
        if emb is None:
            return None
        face_count = int(context.get("face_count", 0)) if context else 0
        cl = clip.classify(None, emb, face_count=face_count)
        if not cl:
            return None
        return {
            "category": cl.get("category"),
            "score": float(cl.get("confidence", 0.0)),
            "confidence": float(cl.get("confidence", 0.0)),
            "top": cl.get("top"),
            "embedding_dim": int(emb.shape[-1]),
            "source": getattr(clip, "model_label", "CLIP"),
        }


class FaceModel(ModelAdapter):
    name = "face"
    doc_model = "InsightFace"
    impl = "InsightFace SCRFD+106(+ArcFace)"
    target = "人物质量（检测/闭眼/主角识别/聚类）"
    runtime = "onnxruntime + insightface"
    note = "SCRFD 检测 + 106 关键点闭眼 + ArcFace 识别；产出人脸质量分与闭眼标记。"

    def available(self) -> bool:
        return bool(self.registry and self.registry.face_ready())

    def _infer(self, img, context):
        face = self.registry.face
        # context 显式带了 face_info（哪怕是 None，表示「已判定无需/无人脸」）则复用，
        # 避免对风景等非人物场景重复跑一次人脸检测。
        if context and "face_info" in context:
            info = context["face_info"]
        else:
            info = face.analyze(img)
        if not info:
            return None
        out = dict(info)
        out["quality"] = face.quality_score(info)
        out["score"] = out["quality"]
        out["source"] = "InsightFace SCRFD+106" + (" +ArcFace" if info.get("recognition") else "")
        return out


class _CLIPAnchorModel(ModelAdapter):
    """情绪 / 叙事 / 瞬间共用：CLIP 零样本「好/坏锚点」相似度差评分。"""

    method = ""  # clip 上的方法名

    def available(self) -> bool:
        return bool(self.registry and self.registry.clip_ready())

    def _infer(self, img, context):
        clip = self.registry.clip
        emb = self._embedding(img, context)
        if emb is None:
            return None
        score = getattr(clip, self.method)(emb)
        if score is None:  # 旧 bank 无锚点 → 优雅降级
            return None
        return {"score": round(float(score), 1), "source": f"{getattr(clip, 'model_label', 'CLIP')} 零样本"}


class EmotionModel(_CLIPAnchorModel):
    name = "emotion"
    doc_model = "EmoNet"
    impl = "CLIP 零样本情绪锚点"
    target = "情绪价值（快乐/惊喜/感动/表情丰沛度）"
    runtime = "onnxruntime + CLIP 特征"
    method = "emotion"
    note = "EmoNet 需人脸裁剪+转 ONNX；以 CLIP 零样本情绪锚点等价评估表情/情绪丰沛度。"


class NarrativeModel(_CLIPAnchorModel):
    name = "narrative"
    doc_model = "BLIP-2"
    impl = "CLIP 零样本叙事锚点"
    target = "叙事价值（故事性/情境/事件理解）"
    runtime = "onnxruntime + CLIP 特征"
    method = "narrative"
    note = "BLIP-2 为数 GB 多模态 LLM、CPU culling 不现实；以 CLIP 零样本叙事锚点等价评分（叙事是分数非生成描述）。"


class MomentModel(_CLIPAnchorModel):
    name = "moment"
    doc_model = "InternVideo2"
    impl = "CLIP 零样本瞬间锚点 + 闭眼修正"
    target = "瞬间价值（峰值动作/表情/决定性瞬间）"
    runtime = "onnxruntime + CLIP 特征"
    method = "moment"
    note = "InternVideo2 为视频大模型、不适合单帧 culling；以 CLIP 零样本瞬间锚点等价评分，并按人脸睁闭眼修正。"

    def _infer(self, img, context):
        out = super()._infer(img, context)
        if out is None:
            return None
        face_info = context.get("face_info") if context else None
        if face_info and face_info.get("any_closed"):
            out["score"] = round(out["score"] * 0.82, 1)  # 闭眼削弱瞬间（与 scoring._apply_soft 一致）
            out["source"] = out["source"] + "（含人脸睁闭眼）"
        return out


class ModelRegistry:
    """模型注册表：统一管理 8 个适配器的状态、惰性加载与推理。"""

    ORDER = [
        TechnicalModel,
        AestheticModel,
        CompositionModel,
        SemanticModel,
        FaceModel,
        EmotionModel,
        NarrativeModel,
        MomentModel,
    ]

    def _roots(self) -> list[Path]:
        """模型搜索根：用户数据目录优先（可写、可下载更新），其次打包内置目录（只读）。"""
        return [r for r in (self.models_dir, self.bundled_dir) if r is not None]

    def _model_dir(self, sub: str) -> Path:
        """解析模型子目录：在各根中取首个已存在的；都不存在则返回用户数据目录下的路径（用于下载写入）。"""
        for root in self._roots():
            if (root / sub).exists():
                return root / sub
        return self.models_dir / sub

    def _clip_dir(self) -> Path:
        """选择生效的 CLIP 模型目录：ViT-L/14 特征库就绪时优先（精度更高），否则 B/32；
        每种都先看用户数据目录、再看打包内置目录。"""
        for sub in ("clip_l14", "clip"):
            for root in self._roots():
                d = root / sub
                if (d / VISION_FILE).exists() and (d / BANK_FILE).exists():
                    return d
        return self.models_dir / "clip"

    def __init__(self, models_dir: Path, bundled_dir: Path | None = None):
        self.models_dir = Path(models_dir)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        # 打包内置模型根（只读）：用户数据目录缺模型时回退，使随安装包分发的模型开箱即用。
        self.bundled_dir = Path(bundled_dir) if bundled_dir else None
        self.settings_path = self.models_dir / "settings.json"
        # 8 个深度推理适配器：持有 registry 反向引用，推理时惰性访问 clip/face 引擎。
        self._adapters = {cls.name: cls(self.models_dir, self) for cls in self.ORDER}
        # CLIP 真实引擎（智能分类 + 深度审美/专项评分），ONNX + CoreML。
        # 优先用 Pro 的 ViT-L/14（更高分类精度），其特征库就绪时自动启用；否则用基础版 ViT-B/32。
        self.clip = CLIPEngine(self._clip_dir())
        # InsightFace 人脸引擎（人脸检测 + 闭眼检测；Pro 放入 ArcFace 后启用人脸识别）。
        self.face = FaceEngine(self._model_dir("face"))
        # YOLOv10 目标检测引擎（Pro 能力：主体识别 / 背景杂乱）。
        self.object = ObjectEngine(self._model_dir("object"))
        # 偏好/审美「数字分身」模型：存到 userData 根目录（data/ 的上级），
        # 这样即使删 data 重建数据库、重装/更新，也不丢已学的分身。跨相薄、跨重新导入累积。
        self.preference_path = self.models_dir.parent.parent / "photographer_twin.json"
        self._migrate_preference_location()
        self.preference = preference.load_model(self.preference_path)
        self.gpu = detect_gpu()
        self.model_weights = self._read_model_weights()
        self.deep_enabled = self._read_deep_enabled()
        # 当前选中的模型包：basic=轻量内置；pro=增强（目标检测 + 人脸识别 + 性别年龄）。
        self.active_pack = self._read_active_pack()
        self._sync_pack()

    def clip_ready(self) -> bool:
        return self.clip is not None and self.clip.available()

    def face_ready(self) -> bool:
        return self.face is not None and self.face.available()

    def object_ready(self) -> bool:
        """目标检测仅在选中 Pro 包且权重就位时生效。"""
        return self.active_pack == "pro" and self.object is not None and self.object.available()

    def _read_active_pack(self) -> str:
        try:
            if self.settings_path.is_file():
                ap = json.loads(self.settings_path.read_text("utf-8")).get("active_pack")
                if ap in MODEL_PACKS:
                    return ap
        except Exception:
            pass
        return "basic"

    def _sync_pack(self) -> None:
        """同步选中包给各引擎。人脸识别 / 性别年龄改归基础版（纯 CPU），权重就位即启用，
        与 basic/pro 选择无关；Pro 专属（GPU）能力（CLIP / YOLO）由各自引擎的权重就位与
        active_pack 决定（见 object_ready）。"""
        if self.face is not None:
            self.face.pro = True

    def pro_downloaded(self) -> bool:
        return all(
            (self.models_dir / f["path"]).exists() for f in MODEL_PACKS["pro"]["files"] if f.get("url")
        )

    def set_active_pack(self, key: str) -> dict:
        """切换模型包。选 Pro 但未下载 → 提示下载；切换后调用方重新推理(rescore)即生效。"""
        if key not in MODEL_PACKS:
            return {
                "ok": False,
                "reason": "未知模型包",
                "active_pack": self.active_pack,
                "packs": self.pack_status(),
            }
        # Pro 增强包（CLIP / YOLO）纯 CPU 即可运行（有 GPU 时自动加速），不再因无 GPU 而禁止启用。
        if key == "pro" and not self.pro_downloaded():
            return {
                "ok": False,
                "needs_download": True,
                "reason": "Pro 增强包尚未下载",
                "active_pack": self.active_pack,
                "packs": self.pack_status(),
            }
        self.active_pack = key
        self._sync_pack()
        self._write_settings()
        return {"ok": True, "active_pack": self.active_pack, "packs": self.pack_status()}

    def _migrate_preference_location(self) -> None:
        """把旧版本存在 data/models/preference.json 的分身搬到 userData 根（更耐久）。"""
        old = self.models_dir / "preference.json"
        if old.is_file() and not self.preference_path.is_file():
            try:
                self.preference_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(old), str(self.preference_path))
                ob = old.with_name("preference.json.bak")
                if ob.is_file():
                    shutil.move(
                        str(ob), str(self.preference_path.with_name(self.preference_path.name + ".bak"))
                    )
                print(f"[preference] 已把分身迁到更耐久的位置: {self.preference_path}", flush=True)
            except Exception as e:
                print(f"[preference] 迁移分身位置失败（继续用旧位置）: {e}", flush=True)
                self.preference_path = old

    def save_preference(self, model: dict) -> None:
        """保存「数字分身」偏好模型并设为当前（下次训练以它为起点继续学习）。"""
        preference.save_model(self.preference_path, model)
        self.preference = model

    def preference_seen(self) -> int:
        return int(self.preference.get("samples_seen", 0)) if self.preference else 0

    # ---------------- 可插拔模型包 ----------------
    def pack_status(self) -> list:
        out = []
        for key, pk in MODEL_PACKS.items():
            files = []
            for f in pk["files"]:
                present = (self.models_dir / f["path"]).exists()
                files.append(
                    {
                        "path": f["path"],
                        "label": f["label"],
                        "size": f.get("size"),
                        "built": f.get("built", False),
                        "present": present,
                    }
                )
            present_n = sum(1 for f in files if f["present"])
            downloadable = [
                f for f in pk["files"] if f.get("url") and not (self.models_dir / f["path"]).exists()
            ]
            out.append(
                {
                    "key": key,
                    "name": pk["name"],
                    "tier": pk["tier"],
                    "desc": pk["desc"],
                    "capabilities": pk["capabilities"],
                    "files": files,
                    "present": present_n,
                    "total": len(files),
                    "status": (
                        "ready" if present_n == len(files) else ("partial" if present_n else "available")
                    ),
                    "download_size": sum(f.get("size", 0) for f in downloadable),
                    "downloadable": bool(downloadable),
                }
            )
        return out

    def capabilities_status(self) -> list:
        out = []
        for cap in CAPABILITIES:
            key = cap["key"]
            pack = cap["pack"]
            if key == "highres":
                # 放入即启用：检测到 clip_l14 同空间模型则「已启用」，否则「规划中」（无自动下载）。
                state = "ready" if self._clip_dir().name == "clip_l14" else "planned"
            elif cap.get("planned"):
                state = "planned"
            elif key in ("object", "clutter"):
                # YOLO（GPU）属 Pro：权重就位即「已启用」，否则提示「下载 Pro」。
                state = "ready" if (self.object is not None and self.object.files_ready()) else "download"
            elif key in ("face_rec", "genderage"):
                # ArcFace / 性别年龄（CPU）属基础版：权重就位即启用，否则属基础包待补齐。
                state = "ready" if (self.face_ready() and self.face.rec_ready()) else "missing"
            elif pack == "pro":
                # CLIP（GPU）深度能力：CLIP 权重就位（下载 Pro 包后）即启用，否则提示「下载 Pro」。
                state = "ready" if self.clip_ready() else "download"
            else:
                # 基础版纯 CPU 能力（人脸检测/闭眼/技术分/构图分）。
                state = "ready" if (self.clip_ready() or self.face_ready()) else "missing"
            item = {**{k: cap[k] for k in ("key", "label", "model", "pack")}, "state": state}
            if cap.get("note"):
                item["note"] = cap["note"]
            out.append(item)
        return out

    def download_pack(self, key: str) -> dict:
        pk = MODEL_PACKS.get(key)
        if not pk:
            return {"ok": False, "reason": "未知模型包", "packs": self.pack_status()}
        # Pro 增强包（CLIP / YOLO）纯 CPU 即可运行（有 GPU 时自动加速），无 GPU 也允许下载。
        done, failed = [], []
        for f in pk["files"]:
            if f.get("built") or not f.get("url"):
                continue
            dest = self.models_dir / f["path"]
            if dest.exists():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(dest.suffix + ".part")
            expected_size = f.get("size")
            error = _download_file(f["url"], tmp, expected_size)
            if error is None and _expected_size_ok(tmp, expected_size):
                tmp.replace(dest)
                done.append(f["path"])
            else:
                partial = tmp.stat().st_size if tmp.exists() else 0
                failed.append(
                    {
                        "path": f["path"],
                        "error": error or "下载文件为空",
                        "partial": partial,
                        "expected": expected_size,
                    }
                )
        if done:  # 重建引擎以加载新模型，无需重启
            if key == "pro":
                # Pro 含 CLIP（B/32）+ YOLO：构建 B/32 文本特征库让 CLIP 真正 available，重建目标检测引擎。
                self.object = ObjectEngine(self._model_dir("object"))
                self._build_clip_bank("clip", MODEL_NAME)
                self._build_clip_bank("clip_l14", "CLIP ViT-L/14")
                # 重选 CLIP 目录：L/14 特征库构建成功则自动升级到高精度分类，否则用 B/32。
                self.clip = CLIPEngine(self._clip_dir())
            elif key == "basic":
                # 基础版含全部 InsightFace（检测/闭眼/识别/性别年龄）：重建人脸引擎并启用全部人脸能力。
                self.face = FaceEngine(self._model_dir("face"))
                self._sync_pack()
        print(f"[packs] 下载 {key}: 完成 {len(done)} 失败 {len(failed)}", flush=True)
        return {"ok": not failed, "downloaded": done, "failed": failed, "packs": self.pack_status()}

    def _build_clip_bank(self, subdir: str, model_label: str) -> None:
        """某 CLIP 目录的视觉/文本/分词器齐备且特征库未建时，本地构建文本特征库。
        失败不影响整体——引擎按 _clip_dir() 回退到可用的模型。"""
        d = self.models_dir / subdir
        needed = [d / "clip_visual.onnx", d / "clip_text.onnx", d / "text_tokenizer.json"]
        if not all(p.exists() for p in needed) or (d / BANK_FILE).exists():
            return
        try:
            build_text_bank(d, model_label=model_label)
            print(f"[packs] 已构建 {model_label} 文本特征库 @ {subdir}", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"[packs] 构建 {model_label} 特征库失败: {e}", flush=True)

    def get(self, name: str) -> ModelAdapter | None:
        return self._adapters.get(name)

    def infer_models(self, img, context: dict | None = None) -> dict:
        """统一跑全部 8 个深度推理适配器，返回 {name: 输出 dict | None}。

        供评分流水线一次性获取所有深度维度的真实推理结果；适配器复用 context 里
        已算好的中间结果（emb/category/technical/composition/face_info），避免重复计算。"""
        ctx = context or {}
        out: dict[str, dict | None] = {}
        for name, adapter in self._adapters.items():
            out[name] = adapter.infer(img, ctx)
        return out

    def status(self) -> list:
        out = []
        for a in self._adapters.values():
            item = a.status()
            item["weight_percent"] = self.model_weights.get(a.name, 0)
            item["enabled_in_mix"] = item["weight_percent"] > 0
            item["provider"] = (
                " / ".join(self.gpu.get("providers", [])) if self.gpu.get("supported") else None
            )
            out.append(item)
        return out

    def config(self) -> dict:
        return {
            "weights": dict(self.model_weights),
            "total": sum(self.model_weights.values()),
            "models": self.status(),
        }

    def _read_deep_enabled(self) -> bool:
        # 深度模型只在当前应用会话中手动开启；重启/退出后默认回到 CPU 纯算法。
        return False

    def _read_model_weights(self) -> dict:
        weights = dict(MODEL_WEIGHT_DEFAULTS)
        try:
            if self.settings_path.is_file():
                data = json.loads(self.settings_path.read_text("utf-8"))
                raw = data.get("model_weights")
                if isinstance(raw, dict):
                    for k in weights:
                        v = raw.get(k)
                        if isinstance(v, (int, float)):
                            weights[k] = int(v)
        except Exception:
            pass
        return self._normalize_weights(weights)

    @staticmethod
    def _normalize_weights(weights: dict) -> dict:
        clean = {k: max(0, min(100, int(weights.get(k, 0)))) for k in MODEL_WEIGHT_DEFAULTS}
        total = sum(clean.values())
        if total == 100:
            return clean
        if total <= 0:
            return dict(MODEL_WEIGHT_DEFAULTS)
        scaled = {k: int(round(v * 100 / total)) for k, v in clean.items()}
        drift = 100 - sum(scaled.values())
        if drift:
            first = next(iter(scaled))
            scaled[first] = max(0, scaled[first] + drift)
        return scaled

    def _write_settings(self) -> None:
        self.settings_path.write_text(
            json.dumps(
                {
                    "deep_enabled": self.deep_enabled,
                    "model_weights": self.model_weights,
                    "active_pack": self.active_pack,
                },
                ensure_ascii=False,
                indent=2,
            ),
            "utf-8",
        )

    def set_config(self, weights: dict) -> dict:
        clean = {k: int(weights.get(k, 0)) for k in MODEL_WEIGHT_DEFAULTS}
        if any(v < 0 or v > 100 for v in clean.values()):
            return {"ok": False, "reason": "每个模型权重必须在 0% 到 100% 之间", **self.config()}
        total = sum(clean.values())
        if total != 100:
            return {"ok": False, "reason": f"模型总权重必须等于 100%，当前为 {total}%", **self.config()}
        self.model_weights = clean
        self._write_settings()
        return {"ok": True, "reason": "模型权重配置已保存", **self.config()}

    def set_deep_enabled(self, enabled: bool) -> dict:
        # 深度模型（CLIP 评分）纯 CPU 即可运行（有 GPU 时自动加速），不再因无 GPU 而禁止开启。
        self.deep_enabled = bool(enabled)
        self._write_settings()
        accel = "GPU 加速" if self.gpu.get("supported") else "CPU"
        return {
            "enabled": self.deep_enabled,
            "ok": True,
            "reason": (f"深度模型已开启（{accel}）" if self.deep_enabled else "深度模型已关闭"),
            "gpu": self.gpu,
        }

    def available_names(self) -> list:
        return [a.name for a in self._adapters.values() if a.available()]

    def any_available(self) -> bool:
        return any(a.available() for a in self._adapters.values())
