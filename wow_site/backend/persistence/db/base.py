from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """ORM 宣告式基底。

    網站正式資料位於 PostgreSQL 的 `wow` schema（見 docs/db/wow-site-db.md）；
    在此綁定 ``MetaData``，所有模型自動落在該 schema，個別模型不需逐一標註。
    """

    metadata = MetaData(schema="wow")
