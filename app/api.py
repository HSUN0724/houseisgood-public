from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.schemas import RecommendationResponse, RequirementKey
from app.services.recommendations import DatasetError, get_recommendations


app = FastAPI(
    title="租得準 API",
    version="0.1.0",
    description="租屋房源 API；預設從 PostgreSQL 讀取資料。",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/api/v1/recommendations", response_model=RecommendationResponse)
def recommendations(
    search: str | None = Query(default=None, max_length=100),
    location: str | None = Query(default=None, max_length=100),
    property_type: str | None = Query(default=None, max_length=100),
    requirements: list[RequirementKey] | None = Query(default=None),
    min_rent: int | None = Query(default=None, ge=0),
    max_rent: int | None = Query(default=None, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
) -> RecommendationResponse:
    if min_rent is not None and max_rent is not None and min_rent > max_rent:
        raise HTTPException(
            status_code=422,
            detail="最低租金不可高於最高租金",
        )

    try:
        return get_recommendations(
            search=search,
            location=location,
            property_type=property_type,
            requirements=requirements or [],
            min_rent=min_rent,
            max_rent=max_rent,
            limit=limit,
        )
    except DatasetError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
