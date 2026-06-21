"""领域错误类型：让 domain 层不依赖 FastAPI 也能表达 HTTP 语义。

domain/services 抛出 EngineError(status, detail)，由 app 层统一的异常处理器
转换成 HTTP 响应，保持与原 sidecar 一致的状态码与报文。
"""

from __future__ import annotations


class EngineError(Exception):
    """带 HTTP 状态码的领域错误。"""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
