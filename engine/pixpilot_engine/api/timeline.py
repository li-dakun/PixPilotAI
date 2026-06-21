"""时间线分段路由。"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ..context import AppContext
from ..domain.timeline import segment_photos
from .deps import context_dep

router = APIRouter()


@router.get("/timeline")
def timeline(root: str, gap_minutes: int = 30, ctx: AppContext = Depends(context_dep)) -> dict:
    rows = ctx.scanner.db.photos_for_timeline(root)
    segments = segment_photos(rows, gap_minutes * 60)
    return {"segments": segments, "total": len(rows), "gap_minutes": gap_minutes}
