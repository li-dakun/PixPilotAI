"""核心编辑器服务（domain）：按完整参数集渲染一张图，返回非破坏性 JPEG。

底层用 imaging.editor_engine（OpenCV 本地引擎）；当人脸关键点模型就绪且参数涉及
五官/妆容时，取 106 关键点做精细重塑。/editor/render 路由与内置插件委托到此处。
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from PIL import Image, ImageOps

from ..errors import EngineError
from ..imaging import editor_engine


class EditingService:
    def __init__(self, scanner) -> None:
        self.scanner = scanner

    def render(
        self,
        photo_id: int,
        params: dict | None = None,
        export: bool = False,
        export_folder: str = "",
    ) -> dict:
        import cv2
        import numpy as np

        scanner = self.scanner
        params = params or {}
        row = scanner.db.get_photo(photo_id)
        if not row:
            raise EngineError(404, "照片不存在")
        try:
            src_path = scanner.preview_path(photo_id)
        except RuntimeError as e:
            raise EngineError(415, str(e))
        if not src_path or not src_path.is_file():
            raise EngineError(404, "原图不存在")

        payload = {"photo_id": photo_id, "params": params, "mtime": src_path.stat().st_mtime, "v": 1}
        digest = hashlib.md5(
            json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:16]
        out_name = f"ed-{photo_id}-{digest}.jpg"
        out_path = scanner.edits_dir / out_name

        if not out_path.is_file():
            try:
                img = Image.open(src_path)
                img = ImageOps.exif_transpose(img)
                if img.mode != "RGB":
                    img = img.convert("RGB")
                if max(img.size) > 2400:  # 预览渲染上限，兼顾速度与清晰度
                    img.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
                bgr = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
                # 精细五官重塑 / 妆容 / 人脸感知磨皮：取 106 关键点（模型就绪时）
                faces = None
                face_eng = getattr(scanner.registry, "face", None)
                face_params = [
                    k for k in editor_engine.ALL_FACE_KEYS if abs(float(params.get(k, 0) or 0)) > 0.01
                ]
                if face_eng is not None and face_params and face_eng.files_ready():
                    try:
                        faces = face_eng.detect_landmarks(bgr)
                    except Exception as fe_err:
                        print(f"[editor] 关键点检测失败，回退近似: {fe_err}", flush=True)
                        faces = None
                out_bgr = editor_engine.render(bgr, params, faces)
                out_rgb = cv2.cvtColor(out_bgr, cv2.COLOR_BGR2RGB)
                Image.fromarray(out_rgb).save(out_path, "JPEG", quality=94, subsampling=0, optimize=True)
            except EngineError:
                raise
            except Exception as e:
                print(f"[editor-fail] id={photo_id}: {e}", flush=True)
                raise EngineError(500, f"渲染失败: {e}")

        export_path = None
        if export:
            src = Path(row["path"])
            safe_folder = Path(export_folder).name if export_folder else "AI修图"
            if safe_folder in ("", ".", ".."):
                safe_folder = "AI修图"
            outdir = src.parent / safe_folder
            outdir.mkdir(exist_ok=True)
            suffix = "预设调整" if safe_folder == "预设调整" else "精修"
            dest = outdir / f"{src.stem}_{suffix}.jpg"
            if dest.exists():
                dest = outdir / f"{src.stem}_{suffix}_{digest[:6]}.jpg"
            shutil.copy2(out_path, dest)
            export_path = str(dest)

        print(f"[editor] id={photo_id} -> {out_path.name}", flush=True)
        return {
            "ok": True,
            "photo_id": photo_id,
            "filename": out_name,
            "url": f"/retouched/{out_name}",
            "path": str(out_path),
            "export_path": export_path,
        }

    def ingest_external(self, photo_id: int, src_path: str) -> dict:
        """把外部宿主（Photoshop + Portraiture）产出的图像写回 edits_dir，
        作为该照片当前的非破坏修图结果，并返回可供前端预览的 /retouched/ 地址。"""
        scanner = self.scanner
        row = scanner.db.get_photo(photo_id)
        if not row:
            raise EngineError(404, "照片不存在")
        src = Path(src_path)
        if not src.is_file():
            raise EngineError(404, "修图结果文件不存在")
        digest = hashlib.md5(
            f"{photo_id}:{src.stat().st_mtime_ns}:{src.stat().st_size}".encode()
        ).hexdigest()[:16]
        out_name = f"ed-{photo_id}-port-{digest}.jpg"
        out_path = scanner.edits_dir / out_name
        try:
            img = Image.open(src)
            img = ImageOps.exif_transpose(img)
            if img.mode != "RGB":
                img = img.convert("RGB")
            img.save(out_path, "JPEG", quality=94, subsampling=0, optimize=True)
        except EngineError:
            raise
        except Exception as e:  # noqa: BLE001
            raise EngineError(500, f"写回修图结果失败: {e}")
        print(f"[editor] ingest id={photo_id} <- {src.name} -> {out_name}", flush=True)
        return {
            "ok": True,
            "photo_id": photo_id,
            "filename": out_name,
            "url": f"/retouched/{out_name}",
            "path": str(out_path),
        }
