"""人脸分析引擎（InsightFace SCRFD 检测 + 2d106 关键点；Pro: ArcFace 识别 + 性别年龄）。

对摄影师最有价值的两件事在这里落地：
  · 人脸检测——数量、大小、清晰度 → 人物专项层评分、主体过小判定
  · 闭眼 / 眯眼检测——106 关键点眼部张合比（EAR），高优先级问题

基础版只需 det_10g.onnx + 2d106det.onnx（开箱即用）。Pro 版放入 w600k_r50.onnx（ArcFace）后
自动启用人脸识别 embedding（供主角识别 / 人脸聚类），放入 genderage.onnx 后给出性别年龄。
依赖 insightface + opencv（已随 Pro 能力安装）；缺任一则整体降级，不影响纯算法与 CLIP。
"""

from __future__ import annotations

import os
import threading
import warnings
from pathlib import Path

import numpy as np

warnings.filterwarnings("ignore")

DET_FILE = "det_10g.onnx"
LAND_FILE = "2d106det.onnx"
REC_FILE = "w600k_r50.onnx"
GA_FILE = "genderage.onnx"

# 经实测标定的 106 关键点眼部轮廓索引（左眼=图像左，右眼=图像右）
EYE_L = list(range(33, 43))
EYE_R = list(range(87, 97))
CLOSED_THRESH = 0.20  # 眼部张合比阈值：< 0.20 视为闭眼/明显眯眼/低头（实测标定）


def _eye_openness(pts: np.ndarray) -> float:
    """眼部张合比：眼睑开合量 / 眼宽，PCA 求主轴，旋转不变。开眼≈0.3+，闭眼≈0.12。"""
    c = pts.mean(0)
    X = pts - c
    try:
        _, _, vt = np.linalg.svd(X, full_matrices=False)
    except np.linalg.LinAlgError:
        return 0.3
    proj = X @ vt[0]
    perp = X @ vt[1]
    width = proj.max() - proj.min()
    height = perp.max() - perp.min()
    return float(height / (width + 1e-6))


def _frontality(kps: np.ndarray) -> float:
    """正脸程度 0~1：用 5 关键点(左眼/右眼/鼻)的左右对称度估侧脸偏航。
    侧脸时单眼会被透视压扁导致 EAR 偏低，需排除以免误报闭眼。1=正脸，0=明显侧脸。"""
    le, re, no = kps[0], kps[1], kps[2]
    dl = abs(no[0] - le[0])
    dr = abs(re[0] - no[0])
    asym = abs(dl - dr) / (dl + dr + 1e-6)
    return float(max(0.0, 1.0 - asym / 0.6))


def _laplacian_var(gray: np.ndarray) -> float:
    lap = -4 * gray[1:-1, 1:-1] + gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:]
    return float(lap.var())


class FaceEngine:
    def __init__(self, face_dir: Path):
        self.dir = Path(face_dir)
        self._lock = threading.Lock()
        self._run_lock = threading.Lock()
        self._loaded = False
        self._det = None
        self._land = None
        self._rec = None  # Pro: ArcFace
        self._ga = None  # Pro: genderage
        self.pro = False  # 选中 Pro 模型包时才跑性别年龄 / 识别
        self._error: str | None = None
        self._provider_label = "CPU"

    def files_ready(self) -> bool:
        return (self.dir / DET_FILE).exists() and (self.dir / LAND_FILE).exists()

    def rec_ready(self) -> bool:
        return (self.dir / REC_FILE).exists()

    def available(self) -> bool:
        if not self.files_ready():
            return False
        return self._ensure_loaded()

    def _ensure_loaded(self) -> bool:
        if self._loaded:
            return self._det is not None and self._land is not None
        with self._lock:
            if self._loaded:
                return self._det is not None and self._land is not None
            self._loaded = True
            providers, ctx_id = self._select_providers()
            try:
                self._load_models(providers, ctx_id)
            except Exception as e:
                if ctx_id >= 0:  # GPU 执行器加载失败 → 回退纯 CPU（保持旧的稳定行为）
                    print(f"[face] GPU 执行器加载失败，回退 CPU: {e}", flush=True)
                    try:
                        self._load_models(["CPUExecutionProvider"], -1)
                    except Exception as e2:
                        self._error = f"人脸引擎加载失败: {e2}"
                        self._det = self._land = None
                        print(f"[face] {self._error}", flush=True)
                else:
                    self._error = f"人脸引擎加载失败: {e}"
                    self._det = self._land = None
                    print(f"[face] {self._error}", flush=True)
            if self._det is not None and self._land is not None:
                print(
                    f"[face] 已加载 InsightFace 检测+关键点 · {self._provider_label}"
                    f"{' +识别' if self._rec else ''}{' +性别年龄' if self._ga else ''}",
                    flush=True,
                )
        return self._det is not None and self._land is not None

    @staticmethod
    def _select_providers() -> tuple[list[str], int]:
        """选择人脸模型执行器。

        CUDA / ROCm / DirectML 上 InsightFace 加速稳定可靠，自动启用（ctx_id>=0）；
        CoreML 对 InsightFace 兼容性不稳，默认仍走 CPU（与历史一致），
        可用环境变量 PIXPILOT_FACE_COREML=1 显式尝试（失败会自动回退 CPU）。"""
        try:
            import onnxruntime as ort

            avail = set(ort.get_available_providers())
        except Exception:
            return ["CPUExecutionProvider"], -1
        gpu = [
            p
            for p in ("CUDAExecutionProvider", "ROCMExecutionProvider", "DmlExecutionProvider")
            if p in avail
        ]
        if os.environ.get("PIXPILOT_FACE_COREML") == "1" and "CoreMLExecutionProvider" in avail:
            gpu.insert(0, "CoreMLExecutionProvider")
        if gpu:
            return gpu + ["CPUExecutionProvider"], 0
        return ["CPUExecutionProvider"], -1

    def _load_models(self, providers: list[str], ctx_id: int) -> None:
        """按给定执行器加载全部 InsightFace 子模型；任一失败则整体抛出，由调用方决定回退。"""
        from insightface.model_zoo import get_model

        det = get_model(str(self.dir / DET_FILE), providers=providers)
        det.prepare(ctx_id=ctx_id, input_size=(640, 640), det_thresh=0.45)
        land = get_model(str(self.dir / LAND_FILE), providers=providers)
        land.prepare(ctx_id=ctx_id)
        rec = ga = None
        if self.rec_ready():
            rec = get_model(str(self.dir / REC_FILE), providers=providers)
            rec.prepare(ctx_id=ctx_id)
        if (self.dir / GA_FILE).exists():
            ga = get_model(str(self.dir / GA_FILE), providers=providers)
            ga.prepare(ctx_id=ctx_id)
        # 仅在全部子模型就绪后才落定，避免半加载状态
        self._det, self._land, self._rec, self._ga = det, land, rec, ga
        sess = getattr(det, "session", None)
        active = list(sess.get_providers()) if sess is not None else providers
        self._provider_label = (
            "CUDA"
            if any("CUDA" in p for p in active)
            else "ROCm"
            if any("ROCM" in p for p in active)
            else "DirectML"
            if any("Dml" in p for p in active)
            else "CoreML (Apple GPU)"
            if any("CoreML" in p for p in active)
            else "CPU"
        )

    @staticmethod
    def _to_bgr(pil_img) -> np.ndarray:
        rgb = np.asarray(pil_img.convert("RGB"))
        return rgb[:, :, ::-1].copy()  # RGB → BGR (insightface/cv2 约定)

    def detect_landmarks(self, bgr: np.ndarray) -> list:
        """供精修编辑器使用：返回每张人脸的 bbox / 5点kps / 106关键点（图像坐标）。

        引擎不可用时返回空列表（调用方应回退到纯几何近似）。"""
        if not self.available():
            return []
        from insightface.app.common import Face

        out = []
        # 多尺度检测：SCRFD 在 640 输入下对“占满画面的大特写脸”得分偏低，
        # 320 输入对大脸更敏感、960 对小脸更敏感。取得分最高的一档。
        best = None
        for isz in [(640, 640), (320, 320), (960, 960)]:
            try:
                with self._run_lock:
                    b, k = self._det.detect(bgr, input_size=isz, max_num=0, metric="default")
            except TypeError:
                with self._run_lock:
                    b, k = self._det.detect(bgr, max_num=0, metric="default")
            if b is not None and len(b) > 0:
                top = float(b[:, 4].max())
                if best is None or top > best[2]:
                    best = (b, k, top)
                if top >= 0.6:
                    break
        if best is None:
            return []
        bboxes, kpss = best[0], best[1]
        for i in range(bboxes.shape[0]):
            score = float(bboxes[i, 4])
            if score < 0.45:
                continue
            f = Face(bbox=bboxes[i, :4], kps=kpss[i], det_score=score)
            try:
                with self._run_lock:
                    self._land.get(bgr, f)
                lmk = np.asarray(f.landmark_2d_106, dtype=np.float32)
            except Exception:
                continue
            out.append(
                {
                    "bbox": [float(v) for v in bboxes[i, :4]],
                    "kps": np.asarray(f.kps, dtype=np.float32).tolist(),
                    "lmk": lmk.tolist(),
                    "score": score,
                }
            )
        return out

    def analyze(self, pil_img) -> dict | None:
        """返回人脸聚合信息；无人脸返回 face_count=0；引擎不可用返回 None。"""
        if not self.available():
            return None
        from insightface.app.common import Face

        bgr = self._to_bgr(pil_img)
        H, W = bgr.shape[:2]
        img_area = float(W * H) or 1.0
        gray = (bgr[:, :, ::-1] @ np.array([0.299, 0.587, 0.114])).astype(np.float32)
        with self._run_lock:
            bboxes, kpss = self._det.detect(bgr, max_num=0, metric="default")
        faces = []
        for i in range(bboxes.shape[0]):
            score = float(bboxes[i, 4])
            if score < 0.5:
                continue
            x1, y1, x2, y2 = (float(v) for v in bboxes[i, :4])
            fw, fh = max(1.0, x2 - x1), max(1.0, y2 - y1)
            area_ratio = (fw * fh) / img_area  # python float（避免 np.float32 无法 JSON 序列化）
            f = Face(bbox=bboxes[i, :4], kps=kpss[i], det_score=score)
            with self._run_lock:
                self._land.get(bgr, f)
                if self.pro and self._ga is not None:  # 选中 Pro 包才跑性别年龄
                    try:
                        self._ga.get(bgr, f)
                    except Exception:
                        pass
            lmk = f.landmark_2d_106
            op_l = _eye_openness(lmk[EYE_L])
            op_r = _eye_openness(lmk[EYE_R])
            # 双眼张合度（取较开的一只）：双眼都低才算闭眼，避免侧脸/眨单眼误报。
            openness = max(op_l, op_r)
            frontal = _frontality(f.kps)
            is_closed = frontal >= 0.55 and openness < CLOSED_THRESH
            # 人脸区域清晰度（Laplacian 方差，按脸宽归一）
            fx1, fy1 = max(0, int(x1)), max(0, int(y1))
            fx2, fy2 = min(W, int(x2)), min(H, int(y2))
            crop = gray[fy1:fy2, fx1:fx2]
            sharp = _laplacian_var(crop) if crop.shape[0] > 4 and crop.shape[1] > 4 else 0.0
            item = {
                "score": round(score, 3),
                "area_ratio": round(area_ratio, 4),
                "openness": round(openness, 3),
                "frontal": round(frontal, 2),
                "closed": is_closed,
                "sharp": round(sharp, 1),
            }
            if getattr(f, "sex", None) is not None:  # Pro genderage
                item["sex"] = str(f.sex)
                item["age"] = int(f.age) if getattr(f, "age", None) is not None else None
            faces.append(item)
        if not faces:
            return {"face_count": 0}
        faces.sort(key=lambda f: f["area_ratio"], reverse=True)
        main = faces[0]
        closed = [f for f in faces if f["closed"]]
        return {
            "face_count": len(faces),
            "main_face_ratio": main["area_ratio"],
            "main_openness": main["openness"],
            "min_openness": round(min(f["openness"] for f in faces), 3),
            "closed_count": len(closed),
            "any_closed": len(closed) > 0,
            "main_sharp": main["sharp"],
            "faces": faces[:8],
            "recognition": self._rec is not None,
        }

    def quality_score(self, info: dict) -> float | None:
        """人物质量分（检测+大小+睁眼+清晰）0~100，给人像/婚礼/儿童等专项层。"""
        if not info or info.get("face_count", 0) == 0:
            return None
        size = info["main_face_ratio"]
        # 大小：太小欠佳，0.05~0.5 较理想
        q_size = (
            float(np.clip((size / 0.05) * 60, 20, 100))
            if size < 0.05
            else float(np.clip(100 - max(0.0, size - 0.5) * 60, 80, 100))
        )
        op = info["main_openness"]
        q_eyes = float(np.clip((op - 0.10) / (0.32 - 0.10) * 100, 0, 100))  # 0.10→0, 0.32→100
        q_sharp = float(np.clip(np.sqrt(max(0.0, info["main_sharp"])) * 3.0, 0, 100))
        score = 0.42 * q_eyes + 0.30 * q_sharp + 0.28 * q_size
        if info.get("any_closed"):
            score = min(score, 55.0)  # 有闭眼，人物质量封顶
        return float(np.clip(score, 0, 100))

    def error(self) -> str | None:
        return self._error
