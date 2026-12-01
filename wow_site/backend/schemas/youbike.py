from pydantic import BaseModel


class YouBikeStation(BaseModel):
    """前端 YouBike 分類使用；欄位刻意沿用臺北市 feed 的命名。"""

    sno: str
    sna: str
    latitude: float
    longitude: float
    available_rent_bikes: int
    available_return_bikes: int
    act: str
    srcUpdateTime: str | None
    city: str
