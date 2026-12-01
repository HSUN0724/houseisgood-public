import Foundation

/// 後端 API 的唯一入口。
///
/// 兩個關鍵約定（見 `backend/security/csrf.py`）：
/// 1. 非 GET 請求一律帶 `Origin: https://wow.idv.tw`，否則會員 API 會被 CSRF 檢查擋成 403。
/// 2. 登入狀態靠 HttpOnly 的 `wow_session` cookie，交給系統 `HTTPCookieStorage` 保存，
///    App 不需要、也讀不到內容。
struct APIClient: Sendable {
    static let shared = APIClient()
    static let baseURL = URL(string: "https://wow.idv.tw/api")!
    static let trustedOrigin = "https://wow.idv.tw"

    private let session: URLSession

    init(session: URLSession? = nil) {
        if let session {
            self.session = session
            return
        }
        let configuration = URLSessionConfiguration.default
        configuration.httpCookieStorage = .shared
        configuration.httpShouldSetCookies = true
        configuration.timeoutIntervalForRequest = 30
        configuration.waitsForConnectivity = false
        self.session = URLSession(configuration: configuration)
    }

    func get<T: Decodable>(_ path: String) async throws -> T {
        try await request(path: path, method: "GET", body: nil)
    }

    func post<T: Decodable>(_ path: String, body: some Encodable) async throws -> T {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        return try await request(path: path, method: "POST", body: encoder.encode(body))
    }

    func post<T: Decodable>(_ path: String) async throws -> T {
        try await request(path: path, method: "POST", body: nil)
    }

    func put<T: Decodable>(_ path: String) async throws -> T {
        try await request(path: path, method: "PUT", body: Data("{}".utf8))
    }

    func delete<T: Decodable>(_ path: String) async throws -> T {
        try await request(path: path, method: "DELETE", body: nil)
    }

    /// SSE 串流：逐行解析 `data: {...}`，適合 AI 助手。
    func eventStream(_ path: String, body: Data) -> AsyncThrowingStream<AssistantEvent, Error> {
        AsyncThrowingStream { continuation in
            let task = Task {
                do {
                    var request = makeRequest(path: path, method: "POST", body: body)
                    request.timeoutInterval = 180
                    let (bytes, response) = try await session.bytes(for: request)
                    guard let http = response as? HTTPURLResponse else {
                        throw APIError.invalidResponse
                    }
                    guard (200..<300).contains(http.statusCode) else {
                        var data = Data()
                        for try await byte in bytes {
                            data.append(byte)
                        }
                        throw APIError.server(status: http.statusCode, message: Self.detailMessage(from: data))
                    }

                    let decoder = JSONDecoder()
                    decoder.keyDecodingStrategy = .convertFromSnakeCase
                    for try await line in bytes.lines {
                        guard line.hasPrefix("data:") else { continue }
                        let payload = line.dropFirst("data:".count).trimmingCharacters(in: .whitespaces)
                        guard let data = payload.data(using: .utf8) else { continue }
                        if let event = try? decoder.decode(AssistantEvent.self, from: data) {
                            continuation.yield(event)
                        }
                    }
                    continuation.finish()
                } catch is CancellationError {
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }

    /// 只需要 HTTP 狀態、不在意回應內容的請求（例如 logout）。
    func postIgnoringResponse(_ path: String) async throws {
        let request = makeRequest(path: path, method: "POST", body: Data("{}".utf8))
        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch let urlError as URLError where urlError.code == .cancelled {
            throw CancellationError()
        } catch {
            #if DEBUG
            SpikeLog.write("request failed \(path): \(String(describing: error))")
            #endif
            throw APIError.network
        }
        guard let http = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }
        guard (200..<300).contains(http.statusCode) else {
            throw APIError.server(status: http.statusCode, message: Self.detailMessage(from: data))
        }
    }

    /// 讓診斷頁能直接看 HTTP 狀態碼，不必先解碼。
    func status(path: String) async -> Int? {
        var request = makeRequest(path: path, method: "GET", body: nil)
        request.timeoutInterval = 10
        guard let (_, response) = try? await session.data(for: request) else { return nil }
        return (response as? HTTPURLResponse)?.statusCode
    }

    // MARK: - Private

    private func request<T: Decodable>(path: String, method: String, body: Data?) async throws -> T {
        let request = makeRequest(path: path, method: method, body: body)

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: request)
        } catch let urlError as URLError where urlError.code == .cancelled {
            throw CancellationError()
        } catch {
            #if DEBUG
            SpikeLog.write("request failed \(path): \(String(describing: error))")
            #endif
            throw APIError.network
        }

        guard let http = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }

        guard (200..<300).contains(http.statusCode) else {
            throw APIError.server(status: http.statusCode, message: Self.detailMessage(from: data))
        }

        do {
            return try Self.decoder.decode(T.self, from: data)
        } catch {
            throw APIError.decoding(String(describing: error))
        }
    }

    private func makeRequest(path: String, method: String, body: Data?) -> URLRequest {
        var request = URLRequest(url: Self.baseURL.appending(path: path))
        request.httpMethod = method
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        if body != nil {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        // 原生 App 沒有瀏覽器自動附帶的 Origin，必須手動補上才會通過 CSRF 檢查。
        if method != "GET" {
            request.setValue(Self.trustedOrigin, forHTTPHeaderField: "Origin")
        }
        request.httpBody = body
        return request
    }

    private static var decoder: JSONDecoder {
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        return decoder
    }

    /// 與前端 `formatApiError` 同邏輯：`detail` 可能是字串、字串陣列或驗證錯誤物件。
    static func detailMessage(from data: Data) -> String {
        guard
            let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
            let detail = object["detail"]
        else {
            return "請求失敗"
        }

        if let message = detail as? String {
            return message
        }

        if let items = detail as? [Any] {
            let messages: [String] = items.map { item in
                if let text = item as? String { return text }
                guard let dict = item as? [String: Any] else { return String(describing: item) }
                let field = (dict["loc"] as? [Any])?
                    .compactMap { $0 as? String }
                    .filter { $0 != "body" }
                    .joined(separator: ".")
                let message = dict["msg"] as? String ?? String(describing: item)
                return (field?.isEmpty == false) ? "\(field!)：\(message)" : message
            }
            return messages.isEmpty ? "請求失敗" : messages.joined(separator: "；")
        }

        if let dict = detail as? [String: Any] {
            return String(describing: dict)
        }

        return "請求失敗"
    }
}
