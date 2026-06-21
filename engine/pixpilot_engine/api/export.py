"""导出路由（委托内置 FolderExporter 背后的 ExportService）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ..context import AppContext
from .deps import context_dep
from .schemas import ExportRequest

router = APIRouter()


@router.post("/export")
def export_photos(req: ExportRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    """把选中照片复制到各自所在目录下的「{label}」子文件夹，保持原始文件名（非破坏）。"""
    return ctx.export.export(req.ids, req.label)
