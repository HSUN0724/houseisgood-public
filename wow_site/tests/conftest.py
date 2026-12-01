"""共用的測試設定。"""

import pytest

from backend.repositories import listing_repository


@pytest.fixture(autouse=True)
def _clear_median_cache():
    """中位數快取是行程層級；每個測試前後都清掉，避免替身資料互相污染。"""
    listing_repository.clear_median_cache()
    yield
    listing_repository.clear_median_cache()
