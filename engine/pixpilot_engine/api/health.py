"""健康检查与关闭。"""

from __future__ import annotations

import os
import threading

from fastapi import APIRouter, Depends

from ..context import AppContext
from ..domain.scanning import HAS_HEIF, HAS_RAWPY, SUPPORTED_EXTS
from .deps import context_dep

router = APIRouter()


@router.get("/health")
def health(ctx: AppContext = Depends(context_dep)) -> dict:
    gpu = ctx.scanner.registry.gpu if ctx.scanner is not None else {}
    return {
        "status": "ok",
        "rawpy": HAS_RAWPY,
        "heif": HAS_HEIF,
        "exts": sorted(SUPPORTED_EXTS),
        "gpu": gpu,
    }


@router.post("/shutdown")
def shutdown() -> dict:
    threading.Timer(0.2, lambda: os._exit(0)).start()
    return {"status": "bye"}
