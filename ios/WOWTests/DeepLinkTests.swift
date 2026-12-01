import XCTest
@testable import WOW

/// `wow://` URL 的解析；Siri 與捷徑都靠這條路徑指定畫面與條件。
final class DeepLinkTests: XCTestCase {
    private func link(_ raw: String) throws -> DeepLink {
        let encoded = raw.addingPercentEncoding(withAllowedCharacters: .urlFragmentAllowed) ?? raw
        let url = try XCTUnwrap(URL(string: encoded), "無法解析 \(raw)")
        return try XCTUnwrap(DeepLink(url: url), "無法辨識 \(raw)")
    }

    func testSearchParsesDistrictsFromCommaAndRepeatedKeys() throws {
        let value = try link("wow://search?district=大安區,信義區&district=中山區")
        guard case .search(let criteria) = value else {
            return XCTFail("應該是搜尋連結，實際是 \(value)")
        }
        XCTAssertEqual(criteria.districts, ["大安區", "信義區", "中山區"])
    }

    func testSearchParsesNumericFilters() throws {
        let value = try link("wow://search?rentMin=10000&rentMax=25000&bedrooms=3&livingRooms=1&bathrooms=2&areaMin=15.5&areaMax=30")
        guard case .search(let criteria) = value else {
            return XCTFail("應該是搜尋連結")
        }
        XCTAssertEqual(criteria.rentMin, 10000)
        XCTAssertEqual(criteria.rentMax, 25000)
        XCTAssertEqual(criteria.bedrooms, 3)
        XCTAssertEqual(criteria.livingRooms, 1)
        XCTAssertEqual(criteria.bathrooms, 2)
        XCTAssertEqual(criteria.areaMin, 15.5)
        XCTAssertEqual(criteria.areaMax, 30)
    }

    func testSearchClampsPageSizeAndForcesFirstPage() throws {
        let value = try link("wow://search?pageSize=999&page=7")
        guard case .search(let criteria) = value else {
            return XCTFail("應該是搜尋連結")
        }
        XCTAssertEqual(criteria.pageSize, 60)
        XCTAssertEqual(criteria.page, 1)
    }

    func testSearchParsesKeywordAndSort() throws {
        let value = try link("wow://search?keyword=電梯,近捷運&sort=updated_at_desc")
        guard case .search(let criteria) = value else {
            return XCTFail("應該是搜尋連結")
        }
        XCTAssertEqual(criteria.keywords, ["電梯", "近捷運"])
        XCTAssertEqual(criteria.sortBy, .updatedAtDesc)
    }

    func testListingFromPath() throws {
        XCTAssertEqual(try link("wow://listing/31820"), .listing(31820))
    }

    func testListingFromQuery() throws {
        XCTAssertEqual(try link("wow://listing?id=42"), .listing(42))
    }

    func testListingWithInvalidIdentifierIsRejected() {
        let url = URL(string: "wow://listing/abc")!
        XCTAssertNil(DeepLink(url: url))
    }

    func testFavoritesCompareAndAssistant() throws {
        XCTAssertEqual(try link("wow://favorites"), .favorites)
        XCTAssertEqual(try link("wow://compare"), .compare)
        XCTAssertEqual(try link("wow://assistant?q=大安區有電梯嗎"), .assistant("大安區有電梯嗎"))
    }

    func testUnknownHostIsRejected() {
        XCTAssertNil(DeepLink(url: URL(string: "wow://nope")!))
    }

    func testOtherSchemeIsRejected() {
        XCTAssertNil(DeepLink(url: URL(string: "https://wow.idv.tw/search")!))
    }
}
