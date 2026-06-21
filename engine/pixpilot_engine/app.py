"""FastAPI 应用工厂：装配 api 路由与统一异常处理。

仅监听 127.0.0.1（由 __main__ 控制），保持本地隐私与离线可用。
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import (
    albums,
    edit,
    export,
    groups,
    health,
    media,
    models,
    photos,
    plugins,
    scan,
    scoring,
    timeline,
)
from .config import ENGINE_TITLE
from .errors import EngineError

# 路由模块（每个域一个 router，保持 thin）
ROUTERS = [
    health,
    scan,
    photos,
    groups,
    timeline,
    albums,
    models,
    scoring,
    media,
    edit,
    export,
    plugins,
]


def create_app() -> FastAPI:
    app = FastAPI(title=ENGINE_TITLE)

    # 引擎只监听 127.0.0.1；放开 CORS 以便渲染进程把 /original 图像绘到 canvas 取色
    # （Portraiture MASKING 取色管需要读取像素，跨源画布否则会被污染）。
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    for mod in ROUTERS:
        app.include_router(mod.router)

    @app.exception_handler(EngineError)
    async def _engine_error_handler(request: Request, exc: EngineError) -> JSONResponse:
        return JSONResponse(status_code=exc.status, content={"detail": exc.detail})

    return app
