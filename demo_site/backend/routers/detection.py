"""偵測功能的 HTTP 介面。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.deps import get_house_repository
from backend.detection.registry import DetectionNotAvailable
from backend.detection.image_loader import ImageDownloadError
from backend.schemas.detection import AnalyzeRequest, AnalyzeResponse, ModelsResponse
from backend.services.detection_service import DetectionService

router = APIRouter(prefix="/detection", tags=["detection"])


def get_detection_service(repo=Depends(get_house_repository)) -> DetectionService:
    return DetectionService(repo)


@router.get("/models", response_model=ModelsResponse)
def list_models():
    from backend.services.detection_service import get_registry

    return get_registry().availability()


@router.post("/analyze", response_model=AnalyzeResponse)
def analyze(
    payload: AnalyzeRequest,
    service: DetectionService = Depends(get_detection_service),
):
    try:
        url, result = service.analyze(
            payload.house_id, payload.sort_order, payload.model_id, payload.conf
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="房源或圖片不存在")
    except DetectionNotAvailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ImageDownloadError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return AnalyzeResponse(
        model_id=result.model_id,
        image_width=result.image_width,
        image_height=result.image_height,
        image_url=url,
        detections=[
            {
                "label": d.label,
                "label_en": d.label_en,
                "class_id": d.class_id,
                "confidence": round(d.confidence, 4),
                "box": [round(v, 2) for v in d.box],
            }
            for d in result.detections
        ],
        inference_ms=result.inference_ms,
    )
