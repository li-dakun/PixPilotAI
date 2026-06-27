"""模型包 / 深度模型开关 / 权重配置路由。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..context import AppContext
from .deps import context_dep
from .schemas import DeepModelRequest, ModelConfigRequest, PackDownloadRequest

router = APIRouter()


def _engine_label(registry) -> str:
    if not registry.deep_enabled:
        return "纯算法引擎"
    return (
        "深度模型 · CLIP ViT-B/32（CoreML）+ 纯算法"
        if registry.clip_ready()
        else "深度模型（CLIP 权重缺失，回退纯算法）"
    )


@router.get("/models/status")
def models_status(ctx: AppContext = Depends(context_dep)) -> dict:
    registry = ctx.scanner.registry
    models = registry.status()
    ready = [m for m in models if m["available"]]
    return {
        "models": models,
        "ready": len(ready),
        "total": len(models),
        "deep_enabled": registry.deep_enabled,
        "gpu": registry.gpu,
        "model_weights": registry.config()["weights"],
        "weight_total": registry.config()["total"],
        "engine": _engine_label(registry),
        "packs": registry.pack_status(),
        "capabilities": registry.capabilities_status(),
        "active_pack": registry.active_pack,
    }


@router.get("/models/packs")
def model_packs(ctx: AppContext = Depends(context_dep)) -> dict:
    registry = ctx.scanner.registry
    return {
        "packs": registry.pack_status(),
        "capabilities": registry.capabilities_status(),
        "active_pack": registry.active_pack,
    }


@router.post("/models/packs/download")
def download_pack(req: PackDownloadRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    registry = ctx.scanner.registry
    result = registry.download_pack(req.pack)
    result["capabilities"] = registry.capabilities_status()
    result["active_pack"] = registry.active_pack
    # GPU 不支持是「按要求禁止下载」的正常结果，原样返回供前端提示，不当作服务端错误。
    if result.get("gpu_unsupported"):
        return result
    if not result["ok"] and not result.get("downloaded"):
        raise HTTPException(500, f"模型包下载失败: {result.get('failed') or result.get('reason')}")
    return result


@router.post("/models/packs/select")
def select_pack(req: PackDownloadRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    """切换当前模型包（basic/pro）。调用方随后 rescore 即按新包重新推理。"""
    registry = ctx.scanner.registry
    result = registry.set_active_pack(req.pack)
    result["capabilities"] = registry.capabilities_status()
    # GPU 不支持 / 需先下载，都是正常业务结果，原样返回供前端提示。
    if result.get("gpu_unsupported") or result.get("needs_download"):
        return result
    if not result["ok"]:
        raise HTTPException(400, result.get("reason") or "切换模型包失败")
    return result


@router.get("/models/config")
def get_model_config(ctx: AppContext = Depends(context_dep)) -> dict:
    return {"ok": True, **ctx.scanner.registry.config()}


@router.post("/models/config")
def set_model_config(req: ModelConfigRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    result = ctx.scanner.registry.set_config(req.weights)
    if not result["ok"]:
        raise HTTPException(400, result["reason"])
    return result


@router.post("/models/deep")
def set_deep_model(req: DeepModelRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    registry = ctx.scanner.registry
    result = registry.set_deep_enabled(req.enabled)
    models = registry.status()
    ready = [m for m in models if m["available"]]
    result.update(
        {
            "models": models,
            "ready": len(ready),
            "total": len(models),
            "model_weights": registry.config()["weights"],
            "weight_total": registry.config()["total"],
            "engine": _engine_label(registry) if result["enabled"] else "纯算法引擎",
        }
    )
    return result
