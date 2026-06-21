"""本地非破坏式修图服务（domain）。

确定性的本地修图管线（影调/磨皮/锐化/背景虚化/证件底），快到可用于预览。
/retouch 路由与内置 LocalRetouch 插件都委托到此处。

图像算子默认走 imaging 层（优先 C++ 引擎，见 workflow F），不可用时 PIL 回退。
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from ..errors import EngineError
from ..imaging import ops


def _clamp(value, low=0, high=100) -> float:
    try:
        return max(low, min(high, float(value)))
    except (TypeError, ValueError):
        return 0.0


def _retouch_subject_mask(size: tuple[int, int]) -> Image.Image:
    w, h = size
    small = Image.new("L", (max(1, w // 4), max(1, h // 4)), 0)
    from PIL import ImageDraw

    draw = ImageDraw.Draw(small)
    sw, sh = small.size
    draw.ellipse((sw * 0.28, sh * 0.18, sw * 0.72, sh * 0.62), fill=170)
    draw.ellipse((sw * 0.20, sh * 0.42, sw * 0.80, sh * 1.08), fill=255)
    mask = small.resize(size, Image.Resampling.LANCZOS)
    return mask.filter(ImageFilter.GaussianBlur(max(12, min(w, h) // 28)))


def _apply_retouch(img: Image.Image, recipe: str, values: dict) -> Image.Image:
    """Deterministic local retouch pipeline. Non-destructive and fast enough for previews."""
    img = ImageOps.exif_transpose(img)
    if img.mode != "RGB":
        img = img.convert("RGB")

    work = img.copy()
    skin = _clamp(values.get("skin"))
    blemish = _clamp(values.get("blemish"))
    tone = _clamp(values.get("tone"))
    eyes = _clamp(values.get("eyes"))
    teeth = _clamp(values.get("teeth"))
    clarity = _clamp(values.get("clarity"))
    denoise = _clamp(values.get("denoise"))
    deblur = _clamp(values.get("deblur"))
    highlight = _clamp(values.get("highlight"))
    detail = _clamp(values.get("detail"))
    bg_blur = _clamp(values.get("blur"))
    clean = _clamp(values.get("clean"))

    recipe_boost = {
        "natural": (1.03, 1.05, 1.03),
        "studio": (1.06, 1.09, 1.08),
        "wedding": (1.05, 1.06, 1.04),
        "id": (1.02, 1.04, 1.02),
    }.get(recipe, (1.03, 1.05, 1.03))

    # 影调：亮度/饱和度/对比度 —— 走 imaging 层（C++ 引擎优先）。
    work = ops.adjust_tone(
        work,
        brightness=recipe_boost[0] + tone / 650,
        saturation=recipe_boost[1] + tone / 900,
        contrast=recipe_boost[2] + clarity / 850,
    )

    if highlight > 0:
        # Compress bright highlights slightly, then restore contrast for a cleaner wedding look.
        gray = work.convert("L")
        hi = gray.point(lambda p: int(max(0, (p - 176) * 2.2)))
        darker = ImageEnhance.Brightness(work).enhance(1 - highlight / 900)
        work = Image.composite(darker, work, hi.filter(ImageFilter.GaussianBlur(18)))

    if denoise > 0 or skin > 0 or blemish > 0:
        radius = 0.4 + (denoise + skin + blemish) / 140
        smooth = ops.gaussian_blur(work, radius)
        mask = _retouch_subject_mask(work.size)
        work = Image.composite(
            smooth, work, mask.point(lambda p: int(p * min(0.68, (skin + blemish + 20) / 140)))
        )

    sharpen_amount = 1 + (clarity + deblur + detail + eyes + teeth) / 260
    work = ops.sharpen(work, sharpen_amount)

    if bg_blur > 0 or clean > 0:
        radius = 0.8 + (bg_blur + clean) / 38
        blurred = ops.gaussian_blur(work, radius)
        subject_mask = _retouch_subject_mask(work.size)
        background_mask = ImageOps.invert(subject_mask)
        work = Image.composite(
            blurred, work, background_mask.point(lambda p: int(p * min(0.82, (bg_blur + clean + 18) / 140)))
        )

    if recipe == "id":
        bg = Image.new("RGB", work.size, (218, 232, 244))
        subject_mask = _retouch_subject_mask(work.size)
        work = Image.composite(work, bg, subject_mask)

    return work


class RetouchService:
    """封装一张照片的本地修图渲染（非破坏，结果落在 edits_dir）。"""

    def __init__(self, scanner) -> None:
        self.scanner = scanner

    def render(
        self,
        photo_id: int,
        recipe: str = "natural",
        values: dict | None = None,
        prompt: str = "",
        export: bool = False,
    ) -> dict:
        scanner = self.scanner
        row = scanner.db.get_photo(photo_id)
        if not row:
            raise EngineError(404, "照片不存在")
        try:
            src_path = scanner.preview_path(photo_id)
        except RuntimeError as e:
            raise EngineError(415, str(e))
        if not src_path or not src_path.is_file():
            raise EngineError(404, "原图不存在")

        values = values or {}
        payload = {
            "photo_id": photo_id,
            "recipe": recipe,
            "values": values,
            "prompt": prompt,
            "mtime": src_path.stat().st_mtime,
        }
        digest = hashlib.md5(
            json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:16]
        out_name = f"{photo_id}-{digest}.jpg"
        out_path = scanner.edits_dir / out_name

        if not out_path.is_file():
            try:
                img = Image.open(src_path)
                img = ImageOps.exif_transpose(img)
                if img.mode != "RGB":
                    img = img.convert("RGB")
                if max(img.size) > 4096:
                    img.thumbnail((4096, 4096), Image.Resampling.LANCZOS)
                edited = _apply_retouch(img, recipe, values)
                edited.save(out_path, "JPEG", quality=94, subsampling=0, optimize=True)
            except Exception as e:
                print(f"[retouch-fail] id={photo_id}: {e}", flush=True)
                raise EngineError(500, f"修图失败: {e}")

        export_path = None
        if export:
            src = Path(row["path"])
            outdir = src.parent / "AI修图"
            outdir.mkdir(exist_ok=True)
            dest = outdir / f"{src.stem}_AI修图.jpg"
            if dest.exists():
                dest = outdir / f"{src.stem}_AI修图_{digest[:6]}.jpg"
            shutil.copy2(out_path, dest)
            export_path = str(dest)

        print(f"[retouch] id={photo_id} recipe={recipe} -> {out_path.name}", flush=True)
        return {
            "ok": True,
            "photo_id": photo_id,
            "filename": out_name,
            "url": f"/retouched/{out_name}",
            "path": str(out_path),
            "export_path": export_path,
            "recipe": recipe,
        }
