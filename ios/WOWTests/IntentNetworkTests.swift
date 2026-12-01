import XCTest
@testable import WOW

/// intent 的網路行為：真的走 `APIClient`，但由 `StubURLProtocol` 回應。
final class IntentNetworkTests: XCTestCase {
    override func tearDown() {
        StubURLProtocol.reset()
        super.tearDown()
    }

    // MARK: - 搜尋

    func testSearchIntentReturnsSpokenSummary() async throws {
        let body = try Fixture.searchBody(
            cards: [
                Fixture.cardJSON(id: 1, title: "大安區三房", rent: 25000),
                Fixture.cardJSON(id: 2, title: "信義區兩房", rent: 22000, district: "信義區")
            ],
            total: 2
        )
        StubURLProtocol.install { _ in .json(body) }

        var intent = SearchListingsIntent(service: TestNetworking.service())
        intent.district = DistrictEntity(id: "大安區")
        intent.rentMax = 25000
        intent.bedrooms = 3

        // 不驗證 dialog 型別，只確認 perform 不拋錯且請求內容正確。
        _ = try await intent.perform()

        let request = try XCTUnwrap(StubURLProtocol.requests.first)
        XCTAssertEqual(request.method, "POST")
        XCTAssertTrue(request.url.hasSuffix("/api/search"), request.url)
        // 原生 App 沒有瀏覽器帶的 Origin，必須自己補上才過得了 CSRF。
        XCTAssertEqual(request.headers["Origin"], "https://wow.idv.tw")
    }

    func testSearchIntentMapsFailureToNetworkError() async {
        StubURLProtocol.install { _ in .json("{}", status: 500) }

        var intent = SearchListingsIntent(service: TestNetworking.service())
        intent.district = DistrictEntity(id: "大安區")

        do {
            _ = try await intent.perform()
            XCTFail("應該要拋出網路錯誤")
        } catch let error as IntentError {
            XCTAssertEqual(error.errorDescription, IntentError.network.errorDescription)
        } catch {
            XCTFail("錯誤型別不對：\(error)")
        }
    }

    // MARK: - WOW 貓

    func testAssistantAnswerReturnsLastAssistantMessage() async throws {
        let stream = """
        data: {"type":"status","label":"正在查房源"}

        data: {"type":"status","label":"整理回覆"}

        data: {"type":"result","conversation_id":9,"title":"大安區電梯","messages":[{"id":1,"role":"user","content":"大安區有電梯嗎","cards":[],"relaxations":[],"cards_total":0},{"id":2,"role":"assistant","content":"大安區有電梯的套房大約兩萬五。","cards":[],"relaxations":[],"cards_total":0}]}

        """
        StubURLProtocol.install { _ in .sse(stream) }

        let answer = try await TestNetworking.service().assistantAnswer("大安區有電梯嗎")
        XCTAssertEqual(answer, "大安區有電梯的套房大約兩萬五。")
    }

    func testAssistantAnswerThrowsOnErrorEvent() async {
        let stream = """
        data: {"type":"error","detail":"額度用完"}

        """
        StubURLProtocol.install { _ in .sse(stream) }

        do {
            _ = try await TestNetworking.service().assistantAnswer("問題")
            XCTFail("應該要拋錯")
        } catch let error as IntentError {
            XCTAssertEqual(error.errorDescription, "額度用完")
        } catch {
            XCTFail("錯誤型別不對：\(error)")
        }
    }

    func testAssistantAnswerThrowsWhenNoResult() async {
        StubURLProtocol.install { _ in .sse("data: {\"type\":\"status\",\"label\":\"思考\"}\n\n") }

        do {
            _ = try await TestNetworking.service().assistantAnswer("問題")
            XCTFail("應該要拋錯")
        } catch let error as IntentError {
            XCTAssertEqual(error.errorDescription, "WOW 貓沒有給出回覆，請稍後再試。")
        } catch {
            XCTFail("錯誤型別不對：\(error)")
        }
    }

    func testAskWowCatMapsUnauthorizedToNeedsLogin() async {
        StubURLProtocol.install { _ in .json("{\"detail\":\"未登入\"}", status: 401) }

        var intent = AskWowCatIntent(service: TestNetworking.service())
        intent.question = "大安區有電梯嗎"

        do {
            _ = try await intent.perform()
            XCTFail("應該要拋錯")
        } catch let error as IntentError {
            XCTAssertEqual(error.errorDescription, IntentError.needsLogin.errorDescription)
        } catch {
            XCTFail("錯誤型別不對：\(error)")
        }
    }

    func testAskWowCatRejectsBlankQuestion() async {
        var intent = AskWowCatIntent(service: TestNetworking.service())
        intent.question = "   "

        do {
            _ = try await intent.perform()
            XCTFail("應該要拋錯")
        } catch let error as IntentError {
            XCTAssertEqual(error.errorDescription, "要問什麼呢？")
        } catch {
            XCTFail("錯誤型別不對：\(error)")
        }
    }
}
