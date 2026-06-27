"""照片列表 / 详情 / 收藏 / 三档状态路由。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..context import AppContext
from ..infra.db import MAX_SCAN_FILES
from .deps import context_dep
from .schemas import DeletePhotosRequest, FavoriteRequest, StatusRequest

router = APIRouter()


@router.get("/photos")
def photos(
    root: str,
    after_id: int = 0,
    limit: int = 500,
    order: str = "id",
    ctx: AppContext = Depends(context_dep),
) -> dict:
    rows = ctx.scanner.db.list_photos(root, after_id, min(limit, MAX_SCAN_FILES), order)
    last_id = max((r["id"] for r in rows), default=after_id)
    return {"photos": rows, "last_id": last_id}


@router.get("/photo/{photo_id}")
def photo_detail(photo_id: int, ctx: AppContext = Depends(context_dep)) -> dict:
    d = ctx.scanner.db.get_photo_detail(photo_id)
    if not d:
        raise HTTPException(404, "照片不存在")
    return d


@router.post("/photos/favorite")
def set_favorite(req: FavoriteRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    ctx.scanner.db.set_favorite(req.ids, req.favorite)
    return {"updated": len(req.ids), "favorite": req.favorite}


@router.post("/photos/delete")
def delete_photos(req: DeletePhotosRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    return ctx.scanner.delete_photos(req.ids)


@router.post("/photos/status")
def set_status(req: StatusRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    if req.status not in ("none", "pick", "maybe", "reject"):
        raise HTTPException(400, f"非法状态: {req.status}")
    # 手动=锁定，聚类不覆盖
    ctx.scanner.db.update_statuses([(req.status, i) for i in req.ids], manual=True)
    return {"updated": len(req.ids), "counts": ctx.scanner.db.status_counts(req.root)}
