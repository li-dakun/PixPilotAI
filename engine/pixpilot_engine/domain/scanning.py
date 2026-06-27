"""扫描与缩略图流水线（domain）：目录遍历 → 元数据/EXIF → 缩略图 + 感知哈希 + 质量评分。

从原 sidecar/scanner.py 拆出（ScanJob + Scanner + 分类/EXIF 助手）；Database 已下沉到 infra.db。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps, ImageStat

from ..infra.db import MAX_SCAN_FILES, Database
from ..ml.clip_engine import PERSON_CATEGORIES
from ..ml.registry import ModelRegistry
from . import preference
from .scoring import compute_scores

HAS_HEIF = False
try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
    HAS_HEIF = True
except ImportError:
    pass

HAS_RAWPY = False
try:
    import rawpy

    HAS_RAWPY = True
except ImportError:
    pass

PIL_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp"}
HEIF_EXTS = {".heic", ".heif"}
RAW_EXTS = {
    ".cr2",
    ".cr3",
    ".crw",  # Canon
    ".nef",
    ".nrw",  # Nikon
    ".raf",  # Fujifilm
    ".arw",
    ".sr2",
    ".srf",  # Sony
    ".dng",
    ".orf",
    ".rw2",
}


def _supported() -> set:
    exts = set(PIL_EXTS)
    if HAS_HEIF:
        exts |= HEIF_EXTS
    if HAS_RAWPY:
        exts |= RAW_EXTS
    return exts


SUPPORTED_EXTS = _supported()

THUMB_SIZE = 320
ANALYSIS_LONG_EDGE = 768
PREVIEW_LONG_EDGE = 4096
DHASH_SIZE = 8
DB_WRITE_BATCH = 256
EXIF_IFD = 0x8769
TAG_DATETIME_ORIGINAL = 36867
TAG_DATETIME = 306
TAG_MODEL = 272


def _env_int(name: str, default: int, *, low: int, high: int) -> int:
    try:
        value = int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default
    return max(low, min(high, value))


SCAN_WORKER_CAP = _env_int("PIXPILOT_SCAN_WORKERS", 6, low=1, high=16)
DEEP_SCAN_WORKER_CAP = _env_int("PIXPILOT_DEEP_SCAN_WORKERS", 3, low=1, high=8)


def compute_dhash(img: Image.Image, size: int = DHASH_SIZE) -> str:
    """行差感知哈希（dHash），返回 16 位十六进制字符串（64 位）。"""
    g = img.convert("L").resize((size + 1, size), Image.LANCZOS)
    px = list(g.getdata())
    w = size + 1
    bits = 0
    for r in range(size):
        base = r * w
        for c in range(size):
            bits = (bits << 1) | (1 if px[base + c] > px[base + c + 1] else 0)
    return format(bits, "016x")


def _score_keyword(text: str, words: tuple[str, ...]) -> int:
    return sum(1 for w in words if w in text)


def _skin_ratio_ycbcr(pixels: list[tuple[int, int, int]]) -> float:
    total = len(pixels) or 1
    hits = 0
    for r, g, b in pixels:
        y = 0.299 * r + 0.587 * g + 0.114 * b
        cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b
        cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b
        if y > 45 and 77 <= cb <= 135 and 133 <= cr <= 185 and r > 60 and g > 35 and b > 20:
            hits += 1
    return hits / total


def classify_category(
    img: Image.Image,
    path: Path,
    exif_info: dict,
    clip=None,
    embedding=None,
    face=None,
) -> str:
    """智能主题识别。

    首选 CLIP 零样本分类（看画面语义，不依赖文件名/EXIF，人像/风景/花卉/建筑等跨门类判定准确）。
    仅在「有人物迹象却没判成人物」时才动用人脸检测做强先验（按需触发，不对每张图都跑人脸，
    控制扫描成本），把误入静物门类的人像救回来。只有 CLIP 权重缺失时才回退到关键词 + EXIF + 颜色启发式。
    """
    if clip is not None and clip.available():
        cl = clip.classify(img, embedding, face_count=0)
        if cl:
            chosen = cl.get("category")
            person_mass = float(cl.get("person_mass", 0.0))
            # 仅在有一定人物概率质量却没判成人物门类时，才花成本做人脸检测确认。
            ambiguous = person_mass >= 20.0 and chosen not in PERSON_CATEGORIES
            if ambiguous and face is not None and face.available():
                info = face.analyze(img)
                fc = int(info.get("face_count", 0)) if info else 0
                if fc > 0:
                    cl = clip.classify(img, embedding, face_count=fc) or cl
            return cl.get("category")

    text = str(path).lower()
    scores = {
        "人像摄影": 0.0,
        "风景摄影": 0.0,
        "街拍摄影": 0.6,
        "婚礼摄影": 0.0,
        "儿童摄影": 0.0,
        "建筑摄影": 0.0,
        "产品摄影": 0.0,
        "美食摄影": 0.0,
        "体育摄影": 0.0,
    }

    keyword_groups = {
        "人像摄影": (
            "portrait",
            "people",
            "person",
            "model",
            "headshot",
            "profile",
            "family",
            "couple",
            "selfie",
            "人像",
            "写真",
            "模特",
            "肖像",
            "证件",
            "职业形象",
            "情侣",
            "合影",
            "人物",
            "自拍",
        ),
        "风景摄影": (
            "landscape",
            "nature",
            "mountain",
            "sea",
            "lake",
            "forest",
            "sunset",
            "beach",
            "river",
            "waterfall",
            "snow",
            "grass",
            "sky",
            "风光",
            "自然",
            "山",
            "海",
            "湖",
            "森林",
            "日落",
            "天空",
            "沙滩",
            "河流",
            "瀑布",
            "雪景",
            "草原",
        ),
        "街拍摄影": (
            "street",
            "daily",
            "life",
            "travel",
            "market",
            "cafe",
            "shop",
            "event",
            "snap",
            "citywalk",
            "documentary",
            "街拍",
            "生活",
            "日常",
            "旅行",
            "市集",
            "咖啡",
            "商店",
            "活动",
            "随拍",
            "纪实",
            "扫街",
        ),
        "婚礼摄影": (
            "wedding",
            "bride",
            "groom",
            "ceremony",
            "engagement",
            "prewedding",
            "婚礼",
            "婚纱",
            "新娘",
            "新郎",
            "婚宴",
            "订婚",
            "迎亲",
        ),
        "儿童摄影": (
            "baby",
            "kid",
            "kids",
            "child",
            "children",
            "toddler",
            "family",
            "宝宝",
            "儿童",
            "孩子",
            "小孩",
            "亲子",
            "婴儿",
            "满月",
            "周岁",
        ),
        "建筑摄影": (
            "city",
            "urban",
            "building",
            "architecture",
            "tower",
            "bridge",
            "skyline",
            "interior",
            "museum",
            "church",
            "temple",
            "城市",
            "建筑",
            "楼",
            "街区",
            "桥",
            "天际线",
            "室内",
            "博物馆",
            "教堂",
            "寺庙",
        ),
        "产品摄影": (
            "product",
            "goods",
            "sku",
            "commerce",
            "ecommerce",
            "packshot",
            "stilllife",
            "watch",
            "jewelry",
            "cosmetic",
            "产品",
            "商品",
            "电商",
            "静物",
            "首饰",
            "腕表",
            "化妆品",
            "包装",
        ),
        "美食摄影": (
            "food",
            "restaurant",
            "dish",
            "meal",
            "cuisine",
            "dessert",
            "coffee",
            "cake",
            "drink",
            "barbecue",
            "美食",
            "食物",
            "菜",
            "餐厅",
            "甜品",
            "蛋糕",
            "饮料",
            "咖啡",
            "火锅",
            "烧烤",
            "料理",
        ),
        "体育摄影": (
            "sport",
            "sports",
            "football",
            "basketball",
            "running",
            "race",
            "marathon",
            "cycling",
            "ski",
            "surf",
            "gym",
            "体育",
            "运动",
            "足球",
            "篮球",
            "跑步",
            "比赛",
            "马拉松",
            "骑行",
            "滑雪",
            "冲浪",
            "健身",
        ),
    }
    for cat, words in keyword_groups.items():
        scores[cat] += _score_keyword(text, words) * 5.0
    keyword_best, keyword_score = max(scores.items(), key=lambda item: item[1])
    if keyword_score >= 10.0:
        return keyword_best

    focal = exif_info.get("focal")
    fnumber = exif_info.get("fnumber")
    if isinstance(focal, (int, float)):
        if focal >= 70:
            scores["人像摄影"] += 2.0
            scores["儿童摄影"] += 0.8
            scores["产品摄影"] += 0.6
            scores["体育摄影"] += 0.8
        elif focal <= 28:
            scores["风景摄影"] += 1.2
            scores["建筑摄影"] += 1.0
            scores["街拍摄影"] += 0.6
    if isinstance(fnumber, (int, float)):
        if fnumber <= 2.4:
            scores["人像摄影"] += 1.2
            scores["儿童摄影"] += 0.8
            scores["美食摄影"] += 0.6
            scores["产品摄影"] += 0.6
        elif fnumber >= 5.6:
            scores["风景摄影"] += 0.8
            scores["建筑摄影"] += 0.8

    sample = img.copy()
    sample.thumbnail((128, 128))
    rgb = sample.convert("RGB")
    pixels = list(rgb.getdata())
    total = len(pixels) or 1
    greenish = sum(1 for r, g, b in pixels if g > r * 1.08 and g > b * 1.08 and g > 70) / total
    blueish = sum(1 for r, g, b in pixels if b > r * 1.1 and b >= g * 0.9 and b > 80) / total
    grayish = sum(1 for r, g, b in pixels if max(r, g, b) - min(r, g, b) < 28 and max(r, g, b) > 55) / total
    warm_food = sum(1 for r, g, b in pixels if r > 110 and g > 55 and r > b * 1.25 and g > b * 0.9) / total
    clean_bg = sum(1 for r, g, b in pixels if max(r, g, b) - min(r, g, b) < 18 and max(r, g, b) > 165) / total
    warm_skin = (
        sum(
            1
            for r, g, b in pixels
            if r > 95 and g > 55 and b > 35 and r > g * 1.12 and g > b * 1.05 and r - b > 35
        )
        / total
    )
    skin_ycbcr = _skin_ratio_ycbcr(pixels)
    w, h = rgb.size
    central = rgb.crop((int(w * 0.25), int(h * 0.18), int(w * 0.75), int(h * 0.82)))
    central_pixels = list(central.getdata())
    central_total = len(central_pixels) or 1
    central_skin = (
        sum(
            1
            for r, g, b in central_pixels
            if r > 95 and g > 55 and b > 35 and r > g * 1.12 and g > b * 1.05 and r - b > 35
        )
        / central_total
    )
    central_skin_ycbcr = _skin_ratio_ycbcr(central_pixels)
    saturation = ImageStat.Stat(rgb.convert("HSV").getchannel("S")).mean[0] / 255.0
    edges = rgb.convert("L").filter(ImageFilter.FIND_EDGES)
    edge_density = ImageStat.Stat(edges).mean[0] / 255.0

    if central_skin_ycbcr > 0.18 or (skin_ycbcr > 0.14 and central_skin_ycbcr > 0.10):
        scores["人像摄影"] += 4.8
        scores["儿童摄影"] += 1.2
        scores["婚礼摄影"] += 0.8
        scores["风景摄影"] -= 1.8
        scores["建筑摄影"] -= 1.0
    elif skin_ycbcr > 0.10:
        scores["人像摄影"] += 2.0
        scores["街拍摄影"] += 1.0

    if greenish > 0.34 and blueish > 0.10 and skin_ycbcr < 0.10:
        scores["风景摄影"] += 3.2
    elif greenish > 0.30 and skin_ycbcr < 0.12:
        scores["风景摄影"] += 2.0
    if blueish > 0.35 and greenish < 0.25 and skin_ycbcr < 0.12:
        scores["风景摄影"] += 2.2
    if central_skin > 0.14 or (warm_skin > 0.16 and central_skin > 0.09):
        scores["人像摄影"] += 2.6
        scores["儿童摄影"] += 1.0
        scores["婚礼摄影"] += 0.8
    elif warm_skin > 0.12:
        scores["街拍摄影"] += 1.1
    if edge_density > 0.22 and grayish > 0.28 and greenish < 0.18 and skin_ycbcr < 0.12:
        scores["建筑摄影"] += 4.2
    elif edge_density > 0.20 and greenish < 0.22 and skin_ycbcr < 0.12:
        scores["建筑摄影"] += 2.2
        scores["街拍摄影"] += 0.8
    if saturation > 0.38 and warm_food > 0.22 and greenish < 0.30 and skin_ycbcr < 0.10:
        scores["美食摄影"] += 4.0
        scores["风景摄影"] -= 1.0
    if clean_bg > 0.24 and edge_density < 0.20 and saturation < 0.48 and skin_ycbcr < 0.08:
        scores["产品摄影"] += 3.4
        scores["风景摄影"] -= 1.2
    if saturation > 0.48 and greenish > 0.20 and blueish < 0.28 and skin_ycbcr < 0.08:
        scores["风景摄影"] += 0.8
    if 0.10 <= greenish <= 0.28 and 0.12 <= warm_skin <= 0.30 and edge_density > 0.13:
        scores["街拍摄影"] += 1.5

    best, best_score = max(scores.items(), key=lambda item: item[1])
    runner_up = max(v for k, v in scores.items() if k != best)
    if best_score < 1.2 or best_score - runner_up < 0.35:
        return "街拍摄影"
    return best


class ScanJob:
    def __init__(self, root: Path, album_id: int | None = None):
        self.id = uuid.uuid4().hex[:8]
        self.root = str(root)
        self.album_id = album_id
        self.state = "running"
        self.phase = "indexing"
        self.total = 0
        self.total_found = 0
        self.done = 0
        self.indexed = 0
        self.analyzed = 0
        self.deleted = 0
        self.current: str | None = None
        self.error: str | None = None
        self.warning: str | None = None
        self._lock = threading.Lock()

    def inc(self, current_name: str, phase: str | None = None) -> None:
        with self._lock:
            self.done += 1
            self.current = current_name
            if phase == "indexing":
                self.indexed += 1
            elif phase == "analyzing":
                self.analyzed += 1

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "id": self.id,
                "root": self.root,
                "state": self.state,
                "phase": self.phase,
                "total": self.total,
                "total_found": self.total_found,
                "done": self.done,
                "indexed": self.indexed,
                "analyzed": self.analyzed,
                "deleted": self.deleted,
                "current": self.current,
                "error": self.error,
                "warning": self.warning,
            }


class Scanner:
    def __init__(self, data_dir: Path, bundled_models: Path | None = None):
        data_dir.mkdir(parents=True, exist_ok=True)
        self.thumbs_dir = data_dir / "thumbs"
        self.previews_dir = data_dir / "previews"
        self.edits_dir = data_dir / "edits"
        self.thumbs_dir.mkdir(exist_ok=True)
        self.previews_dir.mkdir(exist_ok=True)
        self.edits_dir.mkdir(exist_ok=True)
        self.db = Database(data_dir / "photomind.db")
        self.registry = ModelRegistry(data_dir / "models", bundled_dir=bundled_models)
        self._jobs: dict = {}
        threading.Thread(target=self._backfill_missing_categories, daemon=True).start()

    def start_scan(self, root: Path) -> ScanJob:
        album_id = self.db.get_or_create_album(str(root))
        job = ScanJob(root, album_id)
        self._jobs[job.id] = job
        threading.Thread(target=self._run, args=(job, root), daemon=True).start()
        return job

    def _load_score_image(self, r: dict, deep: bool) -> Image.Image:
        """重算用图像。深度模型开启时（要跑人脸/闭眼）从原图载入并压到长边 1408，
        缩略图(320px)对小人脸的关键点太糊会误判；纯算法或原图不可用时回退缩略图。"""
        thumb = Image.open(r["thumb_path"]).convert("RGB")
        if not deep:
            return thumb
        src = Path(r["path"])
        ext = f".{str(r['ext']).lower().lstrip('.')}"
        try:
            if ext in RAW_EXTS:
                if not HAS_RAWPY:
                    return thumb
                img, _, _ = self._load_raw(src)
            elif src.is_file():
                img = Image.open(src)
            else:
                return thumb
            img = ImageOps.exif_transpose(img)
            if img.mode != "RGB":
                img = img.convert("RGB")
            if max(img.size) > 1408:
                img.thumbnail((1408, 1408), Image.LANCZOS)
            return img
        except Exception as e:
            print(f"[rescore-img] id={r['id']} 回退缩略图: {e}", flush=True)
            return thumb

    def rescore(self, root: str) -> int:
        """对已导入照片重算 V2.0 评分（升级旧库 / 评分体系更新后刷新）。
        深度模型开启时用原图（人脸/闭眼需要足够分辨率），否则用缩略图加速。"""
        rows = self.db.photos_for_rescore(root)
        deep = bool(self.registry.deep_enabled)
        done = 0
        for r in rows:
            try:
                img = self._load_score_image(r, deep)
                exif_info = json.loads(r["exif_json"]) if r.get("exif_json") else {}
                shot_at = camera = None
                width = height = None
                src = Path(r["path"])
                ext = f".{str(r['ext']).lower().lstrip('.')}"
                if src.is_file():
                    if ext in RAW_EXTS and HAS_RAWPY:
                        shot_at, camera, raw_info, width, height = self._read_raw_metadata(src)
                    else:
                        with Image.open(src) as src_img:
                            width, height = src_img.size
                            shot_at, camera, raw_info = self._read_exif(src_img)
                    if raw_info:
                        exif_info.update({k: v for k, v in raw_info.items() if v is not None})
                    self.db.update_metadata(
                        r["id"],
                        camera=camera or exif_info.get("camera"),
                        shot_at=shot_at,
                        exif_json=json.dumps(exif_info, ensure_ascii=False) if exif_info else None,
                        width=width,
                        height=height,
                    )
                clip = self.registry.clip
                emb = clip.embed_image(img) if (clip and clip.available()) else None
                score = compute_scores(img, exif_info, r.get("category"), self.registry, embedding=emb)
                self.db.update_score(r["id"], score)
                done += 1
            except Exception as e:
                print(f"[rescore-fail] id={r['id']}: {e}", flush=True)
        print(f"[rescore] root={root} 重算 {done}/{len(rows)} 张", flush=True)
        self.apply_preference(root)
        return done

    def apply_preference(self, root: str | None = None) -> int:
        """用持久化的偏好模型给照片打「喜欢概率」(like_prob)。新导入 / 重算后调用，
        把累积下来的审美立即作用到照片上——这就是「保留之前学习的基础上继续」。"""
        model = self.registry.preference
        if not model:
            return 0
        rows = self.db.photos_with_detail(root)
        pairs = [(preference.predict(model, preference.extract_features(p["detail"])), p["id"]) for p in rows]
        if pairs:
            self.db.update_like_probs(pairs)
        print(f"[preference] 应用数字分身偏好到 {len(pairs)} 张 (root={root or '全部'})", flush=True)
        return len(pairs)

    def get_job(self, job_id: str) -> ScanJob | None:
        return self._jobs.get(job_id)

    def refresh_categories(self, root: str | None = None, overwrite: bool = False) -> dict:
        rows = self.db.photos_for_category_refresh(root=root, overwrite=overwrite)
        if not rows:
            return {"updated": 0, "total": 0}
        mode = "重算" if overwrite else "补全"
        scope = f" root={root}" if root else ""
        print(f"[category] {mode}照片主题分类 {len(rows)} 张{scope}", flush=True)
        updated = 0
        for row in rows:
            path = Path(row["path"])
            if not path.is_file():
                continue
            try:
                ext = f".{row['ext'].lower().lstrip('.')}"
                if ext in RAW_EXTS:
                    if not HAS_RAWPY:
                        continue
                    img, _, _ = self._load_raw(path)
                    _, _, exif_info, _, _ = self._read_raw_metadata(path)
                else:
                    img = Image.open(path)
                    _, _, exif_info = self._read_exif(img)
                img = ImageOps.exif_transpose(img)
                if img.mode != "RGB":
                    img = img.convert("RGB")
                clip = self.registry.clip
                emb = clip.embed_image(img) if (clip and clip.available()) else None
                self.db.update_category(
                    row["id"],
                    classify_category(
                        img, path, exif_info, clip=clip, embedding=emb, face=self.registry.face
                    ),
                )
                updated += 1
            except Exception as e:
                print(f"[category-fail] {path.name}: {e}", flush=True)
        return {"updated": updated, "total": len(rows)}

    def _backfill_missing_categories(self) -> None:
        self.refresh_categories(overwrite=False)

    def delete_album(self, album_id: int) -> dict:
        result = self.db.delete_album(album_id)
        for thumb in result.get("thumbs", []):
            try:
                Path(thumb).unlink(missing_ok=True)
            except Exception as e:
                print(f"[album-delete] 缩略图删除失败 {thumb}: {e}", flush=True)
        result.pop("thumbs", None)
        return result

    def delete_photos(self, ids: list) -> dict:
        """删除照片：清除数据库记录后，连同原始文件与缩略图一并从磁盘移除。"""
        result = self.db.delete_photos(ids)
        for path in result.get("paths", []):
            try:
                Path(path).unlink(missing_ok=True)
            except Exception as e:
                print(f"[photo-delete] 原始文件删除失败 {path}: {e}", flush=True)
        for thumb in result.get("thumbs", []):
            try:
                Path(thumb).unlink(missing_ok=True)
            except Exception as e:
                print(f"[photo-delete] 缩略图删除失败 {thumb}: {e}", flush=True)
        result.pop("paths", None)
        result.pop("thumbs", None)
        return result

    def preview_path(self, photo_id: int) -> Path | None:
        row = self.db.get_photo(photo_id)
        if not row:
            return None
        src = Path(row["path"])
        if not src.is_file():
            return None
        ext = src.suffix.lower()
        if ext in PIL_EXTS:
            return src
        if ext in HEIF_EXTS and HAS_HEIF:
            return self._render_preview(src, photo_id)
        if ext in RAW_EXTS:
            if not HAS_RAWPY:
                raise RuntimeError("RAW 支持未启用，请安装 rawpy 后重启应用")
            return self._render_preview(src, photo_id)
        return src

    def _run(self, job: ScanJob, root: Path) -> None:
        try:
            discovered_files = []
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if not d.startswith(".")]
                for name in sorted(filenames):
                    if name.startswith("."):
                        continue
                    if Path(name).suffix.lower() in SUPPORTED_EXTS:
                        discovered_files.append(Path(dirpath) / name)
            job.total_found = len(discovered_files)
            files = discovered_files
            if len(discovered_files) > MAX_SCAN_FILES:
                job.warning = f"发现 {len(discovered_files)} 张照片，当前单次最多分析 {MAX_SCAN_FILES} 张，已处理前 {MAX_SCAN_FILES} 张。"
                files = discovered_files[:MAX_SCAN_FILES]
            job.total = len(files) * 2
            print(f"[scan {job.id}] 发现 {job.total_found} 个文件，处理 {len(files)} 个", flush=True)

            saved = 0
            index_started = time.monotonic()
            batch = []
            for path in files:
                item = self._index_file(job, path)
                if item is None:
                    continue
                batch.append(item)
                if len(batch) >= DB_WRITE_BATCH:
                    saved += self.db.upsert_photos(batch)
                    batch.clear()
            if batch:
                saved += self.db.upsert_photos(batch)
                batch.clear()
            index_elapsed = max(0.001, time.monotonic() - index_started)
            pruned = self.db.prune_album_missing_paths(
                job.album_id,
                str(root),
                {str(path) for path in discovered_files},
            )
            job.deleted = int(pruned.get("deleted", 0))
            for thumb in pruned.get("thumbs", []):
                try:
                    Path(thumb).unlink(missing_ok=True)
                except Exception as e:
                    print(f"[scan {job.id}] 缩略图清理失败 {thumb}: {e}", flush=True)
            print(
                f"[scan {job.id}] 快速导入完成，索引 {job.indexed} 张，删除失效照片 {job.deleted} 张，"
                f"{index_elapsed:.1f}s，{job.indexed / index_elapsed:.1f} 张/秒",
                flush=True,
            )

            job.phase = "analyzing"
            worker_cap = DEEP_SCAN_WORKER_CAP if self.registry.deep_enabled else SCAN_WORKER_CAP
            workers = max(1, min(worker_cap, (os.cpu_count() or 4) - 1, len(files) or 1))
            analyzed = 0
            analysis_started = time.monotonic()
            with ThreadPoolExecutor(max_workers=workers) as ex:
                futures = [ex.submit(self._process, job, path) for path in files]
                for future in as_completed(futures):
                    item = future.result()
                    if item is None:
                        continue
                    batch.append(item)
                    if len(batch) >= DB_WRITE_BATCH:
                        analyzed += self.db.upsert_photos(batch)
                        batch.clear()
                if batch:
                    analyzed += self.db.upsert_photos(batch)
            self.apply_preference(str(root))  # 重新导入后，累积的审美立即作用到新照片
            job.state = "done"
            job.phase = "done"
            analysis_elapsed = max(0.001, time.monotonic() - analysis_started)
            print(
                f"[scan {job.id}] AI 分析完成，写入/更新 {analyzed} 张，"
                f"{analysis_elapsed:.1f}s，{analyzed / analysis_elapsed:.1f} 张/秒",
                flush=True,
            )
        except Exception as e:
            job.state = "error"
            job.error = str(e)
            print(f"[scan {job.id}] 失败: {e}", flush=True)

    def _index_file(self, job: ScanJob, path: Path) -> dict | None:
        try:
            spath = str(path)
            stat = path.stat()
            ext = path.suffix.lower()
            thumb_path = self.thumbs_dir / (hashlib.md5(spath.encode("utf-8")).hexdigest()[:20] + ".jpg")
            shot_at = time.strftime("%Y:%m:%d %H:%M:%S", time.localtime(stat.st_mtime))
            return {
                "photo": {
                    "path": spath,
                    "filename": path.name,
                    "ext": ext.lstrip("."),
                    "size": stat.st_size,
                    "width": None,
                    "height": None,
                    "shot_at": shot_at,
                    "camera": None,
                    "phash": None,
                    "exif_json": None,
                    "album_id": job.album_id,
                    "category": None,
                    "thumb_path": str(thumb_path),
                    "thumb_ok": 0,
                    "created_at": time.time(),
                },
                "score": None,
            }
        except Exception as e:
            print(f"[index-fail] {path}: {e}", flush=True)
            return None
        finally:
            job.inc(path.name, "indexing")

    def _process(self, job: ScanJob, path: Path) -> dict | None:
        try:
            spath = str(path)
            stat = path.stat()
            ext = path.suffix.lower()
            shot_at: str | None = None
            camera: str | None = None
            exif_info: dict = {}
            width: int | None = None
            height: int | None = None
            phash: str | None = None
            category: str | None = None
            score: dict | None = None
            thumb_ok = 0
            thumb_path = self.thumbs_dir / (hashlib.md5(spath.encode("utf-8")).hexdigest()[:20] + ".jpg")

            try:
                if ext in RAW_EXTS:
                    img, width, height = self._load_raw(path)
                    shot_at, camera, exif_info, width_meta, height_meta = self._read_raw_metadata(path)
                    width = width_meta or width
                    height = height_meta or height
                else:
                    with Image.open(path) as src_img:
                        width, height = src_img.size
                        shot_at, camera, exif_info = self._read_exif(src_img)
                        img = src_img.copy()
                img = ImageOps.exif_transpose(img)
                if img.mode != "RGB":
                    img = img.convert("RGB")
                analysis_img = img.copy()
                if max(analysis_img.size) > ANALYSIS_LONG_EDGE:
                    analysis_img.thumbnail((ANALYSIS_LONG_EDGE, ANALYSIS_LONG_EDGE), Image.LANCZOS)
                clip = self.registry.clip
                emb = clip.embed_image(analysis_img) if (clip and clip.available()) else None
                category = classify_category(
                    analysis_img, path, exif_info, clip=clip, embedding=emb, face=self.registry.face
                )
                score = compute_scores(analysis_img, exif_info, category, self.registry, embedding=emb)
                thumb = analysis_img.copy()
                thumb.thumbnail((THUMB_SIZE, THUMB_SIZE), Image.LANCZOS)
                thumb.save(thumb_path, "JPEG", quality=78)
                thumb_ok = 1
                phash = compute_dhash(thumb)
            except Exception as e:
                print(f"[thumb-fail] {path.name}: {e}", flush=True)

            if not shot_at:
                shot_at = time.strftime("%Y:%m:%d %H:%M:%S", time.localtime(stat.st_mtime))

            return {
                "photo": {
                    "path": spath,
                    "filename": path.name,
                    "ext": ext.lstrip("."),
                    "size": stat.st_size,
                    "width": width,
                    "height": height,
                    "shot_at": shot_at,
                    "camera": camera,
                    "phash": phash,
                    "exif_json": json.dumps(exif_info, ensure_ascii=False) if exif_info else None,
                    "album_id": job.album_id,
                    "category": category,
                    "thumb_path": str(thumb_path),
                    "thumb_ok": thumb_ok,
                    "created_at": time.time(),
                },
                "score": score,
            }
        except Exception as e:
            print(f"[scan-fail] {path}: {e}", flush=True)
            return None
        finally:
            job.inc(path.name, "analyzing")

    @staticmethod
    def _read_exif(img: Image.Image):
        """返回 (shot_at, camera, info)。info 含可读的光圈/快门/ISO/焦距/镜头。"""
        shot_at: str | None = None
        camera: str | None = None
        info: dict = {}
        try:
            exif = img.getexif()
            if not exif:
                return shot_at, camera, info
            model = exif.get(TAG_MODEL)
            if model:
                camera = str(model).replace("\x00", "").strip() or None
            try:
                sub = exif.get_ifd(EXIF_IFD)
            except Exception:
                sub = {}
            raw_dt = sub.get(TAG_DATETIME_ORIGINAL) or exif.get(TAG_DATETIME)
            if raw_dt:
                shot_at = str(raw_dt).strip() or None
            fn = sub.get(33437)  # FNumber
            if fn:
                try:
                    info["fnumber"] = round(float(fn), 1)
                except (TypeError, ValueError):
                    pass
            et = sub.get(33434)  # ExposureTime
            if et:
                try:
                    etf = float(et)
                    info["shutter"] = f"1/{round(1 / etf)}" if 0 < etf < 1 else f"{etf:g}"
                except (TypeError, ValueError, ZeroDivisionError):
                    pass
            iso = sub.get(34855)  # ISOSpeedRatings
            if iso:
                try:
                    info["iso"] = int(iso[0] if isinstance(iso, (tuple, list)) else iso)
                except (TypeError, ValueError):
                    pass
            fl = sub.get(37386)  # FocalLength
            if fl:
                try:
                    info["focal"] = round(float(fl))
                except (TypeError, ValueError):
                    pass
            lens = sub.get(42036)  # LensModel
            if lens:
                info["lens"] = str(lens).replace("\x00", "").strip() or None
            if camera:
                info["camera"] = camera
        except Exception:
            pass
        return shot_at, camera, info

    @staticmethod
    def _read_raw_metadata(path: Path):
        """返回 (shot_at, camera, info, width, height)，用于 RAW 文件补齐机身与拍摄参数。"""
        shot_at: str | None = None
        camera: str | None = None
        info: dict = {}
        width: int | None = None
        height: int | None = None

        if HAS_RAWPY:
            try:
                with rawpy.imread(str(path)) as raw:
                    width, height = raw.sizes.width, raw.sizes.height
                    meta = getattr(raw, "metadata", None)
                    if meta is not None:
                        make = str(getattr(meta, "make", "") or "").replace("\x00", "").strip()
                        model = str(getattr(meta, "model", "") or "").replace("\x00", "").strip()
                        normalized_model = (
                            str(getattr(meta, "normalized_model", "") or "").replace("\x00", "").strip()
                        )
                        camera = normalized_model or " ".join(x for x in (make, model) if x).strip() or None
                        lens = str(getattr(meta, "lens", "") or "").replace("\x00", "").strip()
                        if lens:
                            info["lens"] = lens
                        iso = getattr(meta, "iso_speed", None)
                        if iso:
                            info["iso"] = int(iso)
                        aperture = getattr(meta, "aperture", None)
                        if aperture:
                            info["fnumber"] = round(float(aperture), 1)
                        focal = getattr(meta, "focal_len", None)
                        if focal:
                            info["focal"] = round(float(focal))
                        shutter = getattr(meta, "shutter", None)
                        if shutter:
                            sf = float(shutter)
                            info["shutter"] = f"1/{round(1 / sf)}" if 0 < sf < 1 else f"{sf:g}"
                        ts = getattr(meta, "timestamp", None)
                        if ts:
                            shot_at = time.strftime("%Y:%m:%d %H:%M:%S", time.localtime(int(ts)))
            except Exception as e:
                print(f"[raw-meta-fail] {path.name}: {e}", flush=True)

        try:
            out = subprocess.check_output(
                [
                    "mdls",
                    "-name",
                    "kMDItemAcquisitionModel",
                    "-name",
                    "kMDItemAcquisitionMake",
                    "-name",
                    "kMDItemLensModel",
                    "-name",
                    "kMDItemAcquisitionLensModel",
                    "-name",
                    "kMDItemFNumber",
                    "-name",
                    "kMDItemISOSpeed",
                    "-name",
                    "kMDItemFocalLength",
                    "-name",
                    "kMDItemExposureTimeSeconds",
                    "-name",
                    "kMDItemContentCreationDate",
                    str(path),
                ],
                timeout=2,
            ).decode("utf-8", "ignore")
            md: dict[str, str] = {}
            for line in out.splitlines():
                if " = " not in line:
                    continue
                k, v = line.split(" = ", 1)
                v = v.strip().strip('"')
                if v and v != "(null)":
                    md[k.strip()] = v
            if not camera:
                make = md.get("kMDItemAcquisitionMake", "")
                model = md.get("kMDItemAcquisitionModel", "")
                camera = model or make or None
            lens = md.get("kMDItemLensModel") or md.get("kMDItemAcquisitionLensModel")
            if lens and "lens" not in info:
                info["lens"] = lens
            if "kMDItemFNumber" in md and "fnumber" not in info:
                info["fnumber"] = round(float(md["kMDItemFNumber"]), 1)
            if "kMDItemISOSpeed" in md and "iso" not in info:
                m = re.search(r"\d+", md["kMDItemISOSpeed"])
                if m:
                    info["iso"] = int(m.group(0))
            if "kMDItemFocalLength" in md and "focal" not in info:
                info["focal"] = round(float(md["kMDItemFocalLength"]))
            if "kMDItemExposureTimeSeconds" in md and "shutter" not in info:
                sf = float(md["kMDItemExposureTimeSeconds"])
                info["shutter"] = f"1/{round(1 / sf)}" if 0 < sf < 1 else f"{sf:g}"
            if not shot_at and "kMDItemContentCreationDate" in md:
                shot_at = md["kMDItemContentCreationDate"].replace("-", ":", 2).split(" +")[0]
        except Exception:
            pass

        if camera:
            info["camera"] = camera
        return shot_at, camera, info, width, height

    @staticmethod
    def _load_raw(path: Path):
        with rawpy.imread(str(path)) as raw:
            width, height = raw.sizes.width, raw.sizes.height
            try:
                t = raw.extract_thumb()
                if t.format == rawpy.ThumbFormat.JPEG:
                    img = Image.open(BytesIO(t.data))
                    img.load()
                else:
                    img = Image.fromarray(t.data)
            except Exception:
                rgb = raw.postprocess(half_size=True, use_camera_wb=True)
                img = Image.fromarray(rgb)
        return img, width, height

    def _render_preview(self, path: Path, photo_id: int) -> Path:
        out = self.previews_dir / f"{photo_id}-{hashlib.md5(str(path).encode('utf-8')).hexdigest()[:12]}.jpg"
        try:
            if out.is_file() and out.stat().st_mtime >= path.stat().st_mtime:
                return out
        except OSError:
            pass
        ext = path.suffix.lower()
        if ext in RAW_EXTS:
            with rawpy.imread(str(path)) as raw:
                rgb = raw.postprocess(
                    use_camera_wb=True,
                    no_auto_bright=False,
                    output_bps=8,
                    bright=1.0,
                    demosaic_algorithm=rawpy.DemosaicAlgorithm.AHD,
                )
            img = Image.fromarray(rgb)
        else:
            img = Image.open(path)
            img = ImageOps.exif_transpose(img)
            if img.mode != "RGB":
                img = img.convert("RGB")
        if max(img.size) > PREVIEW_LONG_EDGE:
            img.thumbnail((PREVIEW_LONG_EDGE, PREVIEW_LONG_EDGE), Image.LANCZOS)
        img.save(out, "JPEG", quality=95, subsampling=0, optimize=True)
        return out
