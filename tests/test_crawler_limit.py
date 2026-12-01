import importlib.util
import unittest
from pathlib import Path


CRAWLER_PATH = (
    Path(__file__).resolve().parents[1]
    / "591_webcrawler"
    / "crawler"
    / "crawl_clean_591.py"
)
SPEC = importlib.util.spec_from_file_location("crawl_clean_591", CRAWLER_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Unable to load crawler module from {CRAWLER_PATH}")
CRAWLER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CRAWLER)


class CrawlerLimitTests(unittest.TestCase):
    def test_extract_address_from_current_591_detail_markup(self):
        soup = CRAWLER.BeautifulSoup(
            """
            <section class="block surround">
              <div class="address">
                <p>
                  <span>地址:</span>
                  <span data-gtm-behavior="address" class="load-map">
                    <div class="inline-flex-row">松山區敦化北路145巷</div>
                  </span>
                </p>
                <p><span>所屬社區:</span> 南京東敦化北健康路</p>
              </div>
            </section>
            """,
            "lxml",
        )

        self.assertEqual(CRAWLER.extract_address(soup), "松山區敦化北路145巷")

    def test_extract_district_from_591_breadcrumb_when_street_address_is_hidden(self):
        soup = CRAWLER.BeautifulSoup(
            """
            <section class="crumbs">
              <a href="/?region=1">台北市</a>
              <a href="/?region=1&amp;section=4">松山區</a>
              <a href="/?region=1&amp;section=4&amp;kind=1">整層住家</a>
              <span>R22074993</span>
            </section>
            """,
            "lxml",
        )

        self.assertEqual(CRAWLER.extract_district(soup), "松山區")

    def test_small_limit_fetches_only_first_listing_page(self):
        self.assertEqual(CRAWLER.page_count_for_limit(500, 3), 1)

    def test_limit_over_page_size_fetches_only_required_pages(self):
        self.assertEqual(CRAWLER.page_count_for_limit(500, 31), 2)

    def test_limit_does_not_exceed_available_pages(self):
        self.assertEqual(CRAWLER.page_count_for_limit(1, 90), 1)

    def test_unlimited_crawl_keeps_all_available_pages(self):
        self.assertEqual(CRAWLER.page_count_for_limit(500, None), 500)

    def test_nonpositive_limit_is_rejected(self):
        with self.assertRaises(ValueError):
            CRAWLER.page_count_for_limit(500, 0)


if __name__ == "__main__":
    unittest.main()
