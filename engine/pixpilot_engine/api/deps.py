"""api 依赖装配：把 AppContext 注入到各路由（FastAPI Depends）。"""

from __future__ import annotations

from ..context import AppContext, get_context


def context_dep() -> AppContext:
    return get_context()
