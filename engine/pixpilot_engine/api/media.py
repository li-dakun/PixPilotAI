"""缩略图 / 原图(预览) 文件服务路由。"""

from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from ..context import AppContext
from .deps import context_dep

router = APIRouter()


@router.get("/thumb/{photo_id}")
def thumb(photo_id: int, ctx: AppContext = Depends(context_dep)) -> FileResponse:
    row = ctx.scanner.db.get_photo(photo_id)
    if not row or not row["thumb_ok"] or not Path(row["thumb_path"]).is_file():
        raise HTTPException(404, "缩略图不存在")
    return FileResponse(row["thumb_path"], media_type="image/jpeg")


@router.get("/original/{photo_id}")
def original(photo_id: int, ctx: AppContext = Depends(context_dep)) -> FileResponse:
    try:
        path = ctx.scanner.preview_path(photo_id)
    except RuntimeError as e:
        raise HTTPException(415, str(e))
    if not path or not path.is_file():
        raise HTTPException(404, "原图不存在")
    media_type = mimetypes.guess_type(str(path))[0] or "image/jpeg"
    return FileResponse(str(path), media_type=media_type)
