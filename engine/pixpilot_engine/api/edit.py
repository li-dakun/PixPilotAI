"""修图与核心编辑器渲染路由（委托 domain 服务）。"""

from __future__ import annotations

import os

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from ..context import AppContext
from ..imaging import preset_profiles
from .deps import context_dep
from .schemas import (
    EditorIngestRequest,
    EditorRenderRequest,
    PresetInspectRequest,
    RetouchRequest,
)

router = APIRouter()


@router.post("/retouch")
def retouch_photo(req: RetouchRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    """生成一张真实的非破坏式修图预览/副本（默认走内置 LocalRetouch 插件背后的服务）。"""
    return ctx.retouch.render(req.photo_id, req.recipe, req.values, req.prompt, req.export)


@router.get("/retouched/{filename}")
def retouched(filename: str, ctx: AppContext = Depends(context_dep)) -> FileResponse:
    safe = os.path.basename(filename)
    path = ctx.scanner.edits_dir / safe
    if not path.is_file() or safe != filename:
        raise HTTPException(404, "修图结果不存在")
    return FileResponse(str(path), media_type="image/jpeg")


@router.post("/editor/render")
def editor_render(req: EditorRenderRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    """核心编辑器：按完整参数集渲染一张图（OpenCV 本地引擎），返回非破坏性 JPEG。"""
    return ctx.editing.render(req.photo_id, req.params, req.export, req.export_folder)


@router.post("/editor/ingest")
def editor_ingest(req: EditorIngestRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    """把外部宿主（Photoshop + Portraiture）的修图结果写回项目，返回 /retouched/ 预览地址。"""
    return ctx.editing.ingest_external(req.photo_id, req.src_path)


@router.post("/preset/inspect")
def preset_inspect(req: PresetInspectRequest) -> dict:
    """读取已导入预设的可配置调整项；仅返回可序列化元数据，不暴露文件内容。"""
    return preset_profiles.describe_profile(req.path, req.format)
