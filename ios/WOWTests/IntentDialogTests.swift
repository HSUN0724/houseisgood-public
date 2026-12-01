import XCTest
@testable import WOW

/// Siri 朗讀的句子；這些字串會被直接唸出來，所以逐字驗證。
final class IntentDialogTests: XCTestCase {
    func testSummaryMentionsTotalAndFirstThree() throws {
        let cards = try [
            Fixture.card(id: 1, title: "A", rent: 20000, district: "大安區"),
            Fixture.card(id: 2, title: "B", rent: 22000, district: "信義區"),
            Fixture.card(id: 3, title: "C", rent: 24000, district: "中山區"),
            Fixture.card(id: 4, title: "D", rent: 26000, district: "松山區")
        ]
        let summary = ListingDigest.summary(cards, total: 12)
        XCTAssertTrue(summary.hasPrefix("共 12 間。"), summary)
        XCTAssertTrue(summary.contains("第 1 間，大安區，20,000 元"), summary)
        XCTAssertTrue(summary.contains("第 3 間，中山區，24,000 元"), summary)
        // 最多只唸三間。
        XCTAssertFalse(summary.contains("第 4 間"), summary)
        XCTAssertFalse(summary.contains("松山區"), summary)
    }

    func testSummaryIncludesLayoutAndArea() throws {
        let card = try Fixture.card(id: 1, rent: 25000, bedrooms: 3, livingRooms: 1, bathrooms: 2, areaPing: 24.1)
        let line = ListingDigest.line(for: card)
        XCTAssertEqual(line, "大安區，25,000 元，3 房 1 廳 2 衛，24.1 坪")
    }

    func testSummaryOmitsMissingArea() throws {
        let card = try Fixture.card(id: 1, rent: 9000, areaPing: nil)
        XCTAssertEqual(ListingDigest.line(for: card), "大安區，9,000 元，3 房 1 廳 2 衛")
    }

    func testEmptyResultAsksToRelax() {
        XCTAssertEqual(ListingDigest.summary([], total: 0), "找不到符合的房源，要不要放寬條件？")
    }

    func testEntityLineHasNoLayout() {
        let entity = ListingEntity(id: 7, title: "三房", rent: 18000, district: "板橋區")
        XCTAssertEqual(ListingDigest.line(for: entity), "板橋區，18,000 元")
    }

    func testShortenKeepsShortAnswerIntact() {
        XCTAssertEqual(SpokenAnswer.shorten("大安區三房大約兩萬五。"), "大安區三房大約兩萬五。")
    }

    func testShortenStripsMarkdownAndCutsAtSentence() {
        let long = "**重點**\n" + String(repeating: "這是一段很長的說明。", count: 40)
        let spoken = SpokenAnswer.shorten(long)
        XCTAssertFalse(spoken.contains("**"), spoken)
        XCTAssertFalse(spoken.contains("\n"), spoken)
        XCTAssertLessThanOrEqual(spoken.count, SpokenAnswer.limit + 1, spoken)
        XCTAssertTrue(spoken.hasSuffix("。"), spoken)
    }

    func testErrorMessagesAreSpeakable() {
        XCTAssertEqual(IntentError.needsLogin.errorDescription, "請先在 WOW 挖屋 登入，才能使用這個功能。")
        XCTAssertEqual(IntentError.compareFull.errorDescription, "比較清單最多 4 間，先清掉一間再試。")
        XCTAssertEqual(IntentError.alreadyCompared.errorDescription, "這間已經在比較清單了。")
        XCTAssertEqual(IntentError.empty("自訂").errorDescription, "自訂")
    }
}
