from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image

from pixpilot_engine.domain.editing_service import EditingService


class _Db:
    def __init__(self, path: Path) -> None:
        self.path = path

    def get_photo(self, photo_id: int):
        return {"id": photo_id, "path": str(self.path)}


class _Scanner:
    def __init__(self, path: Path, edits_dir: Path) -> None:
        self.db = _Db(path)
        self.edits_dir = edits_dir
        self.registry = SimpleNamespace(face=None)

    def preview_path(self, photo_id: int) -> Path:
        return self.db.path


def test_editor_export_uses_requested_safe_subfolder(tmp_path):
    source = tmp_path / "DSC_0001.jpg"
    Image.fromarray(np.full((32, 48, 3), 128, np.uint8)).save(source)
    edits = tmp_path / "cache"
    edits.mkdir()
    service = EditingService(_Scanner(source, edits))

    result = service.render(1, {"brightness": 10}, True, "预设调整")
    exported = Path(result["export_path"])
    assert exported.parent == tmp_path / "预设调整"
    assert exported.name.startswith("DSC_0001_预设调整")
    assert exported.is_file()

    safe = service.render(1, {"brightness": 20}, True, "../unsafe")
    safe_path = Path(safe["export_path"])
    assert safe_path.parent == tmp_path / "unsafe"
    assert tmp_path in safe_path.parents
