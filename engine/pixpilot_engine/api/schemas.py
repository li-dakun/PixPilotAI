"""api 请求体（pydantic v1）。集中定义，供各 router 复用。"""

from __future__ import annotations

from typing import List

from pydantic import BaseModel


class ScanRequest(BaseModel):
    root: str


class ClusterRequest(BaseModel):
    root: str
    window_seconds: int = 120
    threshold: int = 12


class StatusRequest(BaseModel):
    root: str
    ids: List[int]
    status: str


class FavoriteRequest(BaseModel):
    ids: List[int]
    favorite: bool


class DeepModelRequest(BaseModel):
    enabled: bool


class ModelConfigRequest(BaseModel):
    weights: dict


class PackDownloadRequest(BaseModel):
    pack: str


class RetouchRequest(BaseModel):
    photo_id: int
    recipe: str = "natural"
    values: dict = {}
    prompt: str = ""
    export: bool = False


class EditorRenderRequest(BaseModel):
    photo_id: int
    params: dict = {}
    export: bool = False
    export_folder: str = ""


class PresetInspectRequest(BaseModel):
    path: str
    format: str = ""


class ExportRequest(BaseModel):
    ids: List[int]
    label: str


class ReweightRequest(BaseModel):
    root: str
    technical: float
    composition: float
    aesthetic: float
    specialized: float = 0.0
    reset: bool = False
