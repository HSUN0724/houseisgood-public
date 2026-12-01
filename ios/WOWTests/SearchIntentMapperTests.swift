import XCTest
@testable import WOW

/// intent 參數 → `SearchCriteria` 的轉換；純函式，不碰網路。
final class SearchIntentMapperTests: XCTestCase {
    func testMapsEveryParameter() {
        let criteria = SearchIntentMapper.makeCriteria(
            district: DistrictEntity(id: "大安區"),
            rentMax: 25000,
            bedrooms: 3,
            keyword: " 電梯 "
        )
        XCTAssertEqual(criteria.districts, ["大安區"])
        XCTAssertEqual(criteria.rentMax, 25000)
        XCTAssertEqual(criteria.bedrooms, 3)
        XCTAssertEqual(criteria.keywords, ["電梯"])
        XCTAssertEqual(criteria.page, 1)
        XCTAssertEqual(criteria.pageSize, SearchIntentMapper.siriPageSize)
    }

    func testEmptyParametersStayEmpty() {
        let criteria = SearchIntentMapper.makeCriteria(
            district: nil,
            rentMax: nil,
            bedrooms: nil,
            keyword: "   "
        )
        XCTAssertTrue(criteria.districts.isEmpty)
        XCTAssertNil(criteria.rentMax)
        XCTAssertNil(criteria.bedrooms)
        XCTAssertTrue(criteria.keywords.isEmpty)
    }

    func testNonPositiveNumbersAreIgnored() {
        let criteria = SearchIntentMapper.makeCriteria(
            district: nil,
            rentMax: 0,
            bedrooms: -1,
            keyword: nil
        )
        XCTAssertNil(criteria.rentMax)
        XCTAssertNil(criteria.bedrooms)
    }

    func testSiriPageSizeStaysSmall() {
        // Siri 只朗讀前三間，所以一次抓 5 筆就夠。
        XCTAssertEqual(SearchIntentMapper.siriPageSize, 5)
    }

    func testDistrictQueryMatchesShortName() async throws {
        let entities = try await DistrictQuery().entities(matching: "大安")
        XCTAssertEqual(entities.map(\.id), ["大安區"])
    }

    func testDistrictQueryFallsBackToFullList() async throws {
        let entities = try await DistrictQuery().entities(matching: "火星")
        XCTAssertEqual(entities.count, HomeDistrictCatalog.all.count)
    }

    func testDistrictQueryWithEmptyStringReturnsAll() async throws {
        let entities = try await DistrictQuery().entities(matching: "  ")
        XCTAssertEqual(entities.count, HomeDistrictCatalog.all.count)
    }
}
