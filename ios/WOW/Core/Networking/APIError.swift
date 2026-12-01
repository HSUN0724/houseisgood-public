import Foundation

/// 對應前端 `lib/api.ts` 的錯誤處理：一律把後端 `detail` 轉成人看得懂的訊息。
enum APIError: LocalizedError, Sendable, Equatable {
    case network
    case invalidResponse
    case decoding(String)
    case server(status: Int, message: String)

    var errorDescription: String? {
        switch self {
        case .network:
            return "無法連線到後端，請確認網路可達"
        case .invalidResponse:
            return "伺服器回應格式不正確"
        case .decoding(let detail):
            return "資料解析失敗：\(detail)"
        case .server(_, let message):
            return message
        }
    }

    /// 讓呼叫端分辨 401（需要重新登入）與其他失敗。
    var statusCode: Int? {
        if case .server(let status, _) = self { return status }
        return nil
    }

    var isUnauthorized: Bool { statusCode == 401 }
}
