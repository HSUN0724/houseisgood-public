import Foundation
@testable import WOW

/// 測試用的 URLSession 攔截器：所有請求都由測試指定的 handler 回應，
/// 不連網、也不碰真的 `wow.idv.tw`。
final class StubURLProtocol: URLProtocol {
    struct Stub {
        var status: Int = 200
        var body: Data = Data()
        var headers: [String: String] = [:]

        static func json(_ text: String, status: Int = 200) -> Stub {
            Stub(
                status: status,
                body: Data(text.utf8),
                headers: ["Content-Type": "application/json"]
            )
        }

        static func sse(_ text: String, status: Int = 200) -> Stub {
            Stub(
                status: status,
                body: Data(text.utf8),
                headers: ["Content-Type": "text/event-stream"]
            )
        }
    }

    struct RecordedRequest {
        let method: String
        let url: String
        let headers: [String: String]
    }

    private static let lock = NSLock()
    nonisolated(unsafe) private static var handler: (@Sendable (URLRequest) -> Stub)?
    nonisolated(unsafe) private static var recorded: [RecordedRequest] = []

    static func install(_ handler: @escaping @Sendable (URLRequest) -> Stub) {
        lock.lock()
        self.handler = handler
        recorded = []
        lock.unlock()
    }

    static func reset() {
        lock.lock()
        handler = nil
        recorded = []
        lock.unlock()
    }

    static var requests: [RecordedRequest] {
        lock.lock()
        defer { lock.unlock() }
        return recorded
    }

    override class func canInit(with request: URLRequest) -> Bool { true }

    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        Self.lock.lock()
        let stub = Self.handler?(request) ?? Stub(status: 500)
        Self.recorded.append(
            RecordedRequest(
                method: request.httpMethod ?? "GET",
                url: request.url?.absoluteString ?? "",
                headers: request.allHTTPHeaderFields ?? [:]
            )
        )
        Self.lock.unlock()

        let response = HTTPURLResponse(
            url: request.url ?? URL(string: "https://wow.idv.tw/api")!,
            statusCode: stub.status,
            httpVersion: "HTTP/1.1",
            headerFields: stub.headers
        )!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: stub.body)
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}
}

enum TestNetworking {
    static func session() -> URLSession {
        let configuration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [StubURLProtocol.self]
        configuration.httpCookieStorage = nil
        return URLSession(configuration: configuration)
    }

    static func service() -> WOWService {
        WOWService(client: APIClient(session: session()))
    }
}

enum Fixture {
    private static var decoder: JSONDecoder {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return decoder
    }

    /// 最小可用的一張卡片（JSON 形狀，key 用 snake_case）。
    static func cardJSON(
        id: Int,
        title: String? = "大安區三房",
        rent: Int = 25000,
        district: String = "大安區",
        bedrooms: Int? = 3,
        livingRooms: Int? = 1,
        bathrooms: Int? = 2,
        areaPing: Double? = 24.1
    ) -> [String: Any] {
        var object: [String: Any] = [
            "id": id,
            "rent": rent,
            "kind": 1,
            "rental_type": "整層住家",
            "district": district,
            "furniture": [],
            "amenities": []
        ]
        if let title { object["title"] = title }
        if let bedrooms { object["bedrooms"] = bedrooms }
        if let livingRooms { object["living_rooms"] = livingRooms }
        if let bathrooms { object["bathrooms"] = bathrooms }
        if let areaPing { object["area_ping"] = areaPing }
        return object
    }

    static func card(
        id: Int,
        title: String? = "大安區三房",
        rent: Int = 25000,
        district: String = "大安區",
        bedrooms: Int? = 3,
        livingRooms: Int? = 1,
        bathrooms: Int? = 2,
        areaPing: Double? = 24.1
    ) throws -> ListingCard {
        let object = cardJSON(
            id: id,
            title: title,
            rent: rent,
            district: district,
            bedrooms: bedrooms,
            livingRooms: livingRooms,
            bathrooms: bathrooms,
            areaPing: areaPing
        )
        let data = try JSONSerialization.data(withJSONObject: object)
        return try decoder.decode(ListingCard.self, from: data)
    }

    static func searchBody(cards: [[String: Any]], total: Int? = nil) throws -> String {
        let payload: [String: Any] = [
            "items": cards,
            "total": total ?? cards.count,
            "page": 1,
            "page_size": cards.count
        ]
        let data = try JSONSerialization.data(withJSONObject: payload)
        return String(decoding: data, as: UTF8.self)
    }

    static func detailBody(id: Int, title: String = "大安區三房", rent: Int = 25000) -> String {
        """
        {"id":\(id),"title":"\(title)","rent":\(rent),"kind":1,
         "rental_type":"整層住家","district":"大安區","furniture":[],"amenities":[],
         "images":[]}
        """
    }
}
