import XCTest
@testable import WOW

/// 「把第一個加入比較」靠這份快取指名房源，所以要確定寫入、上限與清除都正確。
final class IntentListingCacheTests: XCTestCase {
    override func setUp() {
        super.setUp()
        IntentListingCache.clear()
    }

    override func tearDown() {
        IntentListingCache.clear()
        super.tearDown()
    }

    func testSaveThenLoadRoundTrips() throws {
        let cards = try [
            Fixture.card(id: 1, title: "A", rent: 20000, district: "大安區"),
            Fixture.card(id: 2, title: "B", rent: 22000, district: "信義區")
        ]
        IntentListingCache.save(cards)

        let entries = IntentListingCache.load()
        XCTAssertEqual(entries.map(\.id), [1, 2])
        XCTAssertEqual(entries.first?.title, "A")
        XCTAssertEqual(entries.last?.district, "信義區")
    }

    func testSaveKeepsOnlyFive() throws {
        let cards = try (1...8).map { try Fixture.card(id: $0, title: "房\($0)") }
        IntentListingCache.save(cards)

        let entries = IntentListingCache.load()
        XCTAssertEqual(entries.count, IntentListingCache.limit)
        XCTAssertEqual(entries.map(\.id), [1, 2, 3, 4, 5])
    }

    func testEmptySaveLeavesCacheUntouched() throws {
        IntentListingCache.save([try Fixture.card(id: 1, title: "A")])
        IntentListingCache.save([])

        XCTAssertEqual(IntentListingCache.load().map(\.id), [1])
    }

    func testClearRemovesEverything() throws {
        IntentListingCache.save([try Fixture.card(id: 1, title: "A")])
        IntentListingCache.clear()

        XCTAssertTrue(IntentListingCache.load().isEmpty)
    }

    func testMissingTitleIsStoredAsEmptyString() throws {
        IntentListingCache.save([try Fixture.card(id: 9, title: nil)])

        let entry = try XCTUnwrap(IntentListingCache.load().first)
        XCTAssertEqual(entry.title, "")
        XCTAssertEqual(ListingEntity(entry).spokenName, "房源 9")
    }
}
