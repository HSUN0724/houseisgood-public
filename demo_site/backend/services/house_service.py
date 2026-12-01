from backend.db.transaction import Transactional
from backend.db.unit_of_work import UnitOfWork
from backend.models.house import HouseRaw
from backend.repositories.protocols import HouseRepositoryProtocol
from backend.schemas.house import (
    HouseCardResponse,
    HouseDetailResponse,
    HouseImageResponse,
    HouseListResponse,
    HouseQuery,
)
from backend.services.image_url import to_thumbnail


class HouseService:
    def __init__(self, repository: HouseRepositoryProtocol, uow: UnitOfWork):
        self.repository = repository
        self.uow = uow

    def search_houses(self, query: HouseQuery) -> HouseListResponse:
        rows = self.repository.search(query)
        covers = self.repository.cover_urls([r.house_id for r, _ in rows])
        items = [
            HouseCardResponse(
                house_id=row.house_id,
                title=row.title,
                rent=row.rent,
                pattern_text=row.pattern_text,
                sqm_text=row.sqm_text,
                full_address=row.full_address,
                district=district,
                cover_image_url=to_thumbnail(covers[row.house_id]) if row.house_id in covers else None,
            )
            for row, district in rows
        ]
        return HouseListResponse(
            items=items,
            total=self.repository.count(query),
            limit=query.limit,
            offset=query.offset,
        )

    def get_house_detail(self, house_id: str) -> HouseDetailResponse | None:
        row = self.repository.get_detail(house_id)
        if row is None:
            return None
        return HouseDetailResponse(
            house_id=row.house_id,
            title=row.title,
            rent=row.rent,
            kind=row.kind,
            pattern_text=row.pattern_text,
            sqm_text=row.sqm_text,
            floor_text=row.floor_text,
            full_address=row.full_address,
            pet_text=row.pet_text,
            cook_text=row.cook_text,
            rental_period=row.rental_period,
            upload_text=row.upload_text,
            identity_text=row.identity_text,
            description=row.description,
            images=[
                HouseImageResponse(
                    url=image.url,
                    thumbnail_url=to_thumbnail(image.url),
                    sort_order=image.sort_order,
                )
                for image in row.house_raw_image
            ],
        )

    def list_districts(self) -> list[tuple[str, int]]:
        return self.repository.districts()

    def list_mrt_buckets(self) -> list[tuple[str, int]]:
        return self.repository.mrt_buckets()

    @Transactional()
    def create_house(self, row: HouseRaw) -> dict:
        self.repository.add(row)
        return {"house_id": row.house_id}
