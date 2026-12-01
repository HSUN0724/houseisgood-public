"""偵測功能的 API 契約。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ModelInfo(BaseModel):
    id: str
    label: str
    weights: str
    available: bool


class ModelsResponse(BaseModel):
    available: bool
    reason: str | None = None
    models: list[ModelInfo] = Field(default_factory=list)


class AnalyzeRequest(BaseModel):
    house_id: str
    sort_order: int = Field(ge=0)
    model_id: str | None = None
    conf: float = Field(default=0.25, ge=0.05, le=0.95)


class DetectionBox(BaseModel):
    label: str
    label_en: str
    class_id: int
    confidence: float
    box: list[float]  # [x1, y1, x2, y2] 原圖像素座標


class AnalyzeResponse(BaseModel):
    model_id: str
    image_width: int
    image_height: int
    image_url: str
    detections: list[DetectionBox] = Field(default_factory=list)
    inference_ms: float
