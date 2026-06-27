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


class DeletePhotosRequest(BaseModel):
    ids: List[int]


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


class EditorIngestRequest(BaseModel):
    """把外部宿主（如 Photoshop + Portraiture）产出的修图结果写回项目。"""

    photo_id: int
    src_path: str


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


class ScoringRulesRequest(BaseModel):
    """保存评分规则（三大维度及其子类型权重）。root 非空时对该相薄即时重算。"""

    rules: dict
    root: str = ""
