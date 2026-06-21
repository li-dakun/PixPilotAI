"""相薄列表/删除与分类重建路由。"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from ..context import AppContext
from .deps import context_dep
from .schemas import ScanRequest

router = APIRouter()


@router.get("/albums")
def albums(ctx: AppContext = Depends(context_dep)) -> dict:
    return {"albums": ctx.scanner.db.list_albums()}


@router.delete("/albums/{album_id}")
def delete_album(album_id: int, ctx: AppContext = Depends(context_dep)) -> dict:
    result = ctx.scanner.delete_album(album_id)
    if not result.get("deleted"):
        raise HTTPException(404, "相薄不存在")
    return result


@router.post("/categories/rebuild")
def rebuild_categories(req: ScanRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    root = Path(req.root).expanduser()
    return ctx.scanner.refresh_categories(str(root), overwrite=True)
