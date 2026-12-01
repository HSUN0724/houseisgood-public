"""自訂 SQLAlchemy 型別。"""

from sqlalchemy import types


class GeographyPoint(types.UserDefinedType):
    """PostGIS 的 ``geography(Point, 4326)``。

    只為了讓 ORM metadata 與資料庫的 DDL 一致（供 Alembic autogenerate 比對），
    避免為了單一欄位引入 geoalchemy2 相依。應用程式不透過 ORM 讀寫此欄位。
    """

    cache_ok = True

    def get_col_spec(self, **kw: object) -> str:
        return "geography(Point, 4326)"


class GeometryPolygon(types.UserDefinedType):
    """PostGIS 的 ``geometry(MultiPolygon, 4326)``。

    行政區邊界只由匯入腳本寫入，查詢時用 ``ST_Contains`` 判斷點位；
    ORM 不直接讀寫幾何內容，因此不引入 geoalchemy2。
    """

    cache_ok = True

    def get_col_spec(self, **kw: object) -> str:
        return "geometry(MultiPolygon, 4326)"
