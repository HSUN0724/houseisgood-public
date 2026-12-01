import XCTest
@testable import WOW

/// `ListingEntityQuery` 的三條路徑：本機快取、編號查詳情、關鍵字搜尋。
final class ListingEntityQueryTests: XCTestCase {
    override func setUp() {
        super.setUp()
        IntentListingCache.clear()
        StubURLProtocol.reset()
    }

    override func tearDown() {
        IntentListingCache.clear()
        StubURLProtocol.reset()
        super.tearDown()
    }

    func testCachedEntryAnswersWithoutNetwork() async throws {
        IntentListingCache.save([try Fixture.card(id: 31820, title: "大安區三房", rent: 25000)])
        StubURLProtocol.install { _ in .json("{}", status: 500) }

        let entities = try await ListingEntityQuery(service: TestNetworking.service())
            .entities(for: [31820])

        XCTAssertEqual(entities.count, 1)
        XCTAssertEqual(entities.first?.id, 31820)
        XCTAssertEqual(entities.first?.spokenName, "大安區三房")
        XCTAssertTrue(StubURLProtocol.requests.isEmpty, "有快取就不該打 API")
    }

    func testMissingIdentifierFallsBackToDetailEndpoint() async throws {
        StubURLProtocol.install { request in
            if request.url?.path.hasSuffix("/listings/77") == true {
                return .json(Fixture.detailBody(id: 77, title: "板橋兩房", rent: 18000))
            }
            return .json("{}", status: 404)
        }

        let entities = try await ListingEntityQuery(service: TestNetworking.service())
            .entities(for: [77])

        XCTAssertEqual(entities.map(\.id), [77])
        XCTAssertEqual(entities.first?.district, "大安區")
        XCTAssertEqual(StubURLProtocol.requests.first?.url.hasSuffix("/api/listings/77"), true)
    }

    func testMatchingPrefersCachedTitleAndDistrict() async throws {
        IntentListingCache.save([
            try Fixture.card(id: 1, title: "大安區電梯三房", district: "大安區"),
            try Fixture.card(id: 2, title: "信義區兩房", district: "信義區")
        ])
        StubURLProtocol.install { _ in .json("{}", status: 500) }

        let entities = try await ListingEntityQuery(service: TestNetworking.service())
            .entities(matching: "信義")

        XCTAssertEqual(entities.map(\.id), [2])
        XCTAssertTrue(StubURLProtocol.requests.isEmpty)
    }

    func testMatchingNumericStringGoesToDetail() async throws {
        StubURLProtocol.install { _ in
            .json(Fixture.detailBody(id: 31820, title: "大安區三房", rent: 25000))
        }

        let entities = try await ListingEntityQuery(service: TestNetworking.service())
            .entities(matching: "31820")

        XCTAssertEqual(entities.map(\.id), [31820])
    }

    func testMatchingKeywordFallsBackToSearch() async throws {
        let body = try Fixture.searchBody(
            cards: [Fixture.cardJSON(id: 5, title: "有電梯的套房", rent: 12000)],
            total: 1
        )
        StubURLProtocol.install { _ in .json(body) }

        let entities = try await ListingEntityQuery(service: TestNetworking.service())
            .entities(matching: "電梯")

        XCTAssertEqual(entities.map(\.id), [5])
        XCTAssertEqual(StubURLProtocol.requests.first?.url.hasSuffix("/api/search"), true)
    }

    func testSuggestedEntitiesComeFromCache() async throws {
        IntentListingCache.save([try Fixture.card(id: 3, title: "中山區套房", district: "中山區")])

        let entities = try await ListingEntityQuery(service: TestNetworking.service()).suggestedEntities()

        XCTAssertEqual(entities.map(\.id), [3])
    }
}
