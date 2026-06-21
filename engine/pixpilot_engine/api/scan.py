"""导入扫描路由。"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from ..context import AppContext
from .deps import context_dep
from .schemas import ScanRequest

router = APIRouter()


@router.post("/scan")
def start_scan(req: ScanRequest, ctx: AppContext = Depends(context_dep)) -> dict:
    root = Path(req.root).expanduser()
    if root.is_file():
        root = root.parent
    if not root.is_dir():
        raise HTTPException(400, f"目录不存在: {root}")
    job = ctx.scanner.start_scan(root)
    return {"job_id": job.id}


@router.get("/scan/{job_id}")
def scan_status(job_id: str, ctx: AppContext = Depends(context_dep)) -> dict:
    job = ctx.scanner.get_job(job_id)
    if job is None:
        raise HTTPException(404, "扫描任务不存在")
    return job.snapshot()
