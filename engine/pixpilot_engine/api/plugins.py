"""插件清单路由：列出 5 类扩展点下已注册的插件（内置/外置）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ..context import AppContext
from .deps import context_dep

router = APIRouter()


@router.get("/plugins")
def list_plugins(ctx: AppContext = Depends(context_dep)) -> dict:
    return ctx.plugins.list()
