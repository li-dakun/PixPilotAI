"""pytest 共享夹具：构建一个临时数据目录上的引擎应用。"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def app_client():
    from fastapi.testclient import TestClient

    from pixpilot_engine.app import create_app
    from pixpilot_engine.config import Settings
    from pixpilot_engine.context import build_context

    tmp = Path(tempfile.mkdtemp(prefix="pixpilot_test_"))
    build_context(Settings(data_dir=tmp, port=8123))
    return TestClient(create_app())
