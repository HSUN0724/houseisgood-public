import Foundation

struct SessionUser: Codable, Identifiable, Sendable, Hashable {
    let id: Int
    let nickname: String
    let email: String
    let isLandlord: Bool?

    var displayName: String { nickname.isEmpty ? email : nickname }
}

/// `POST /api/login` 與 `GET /api/me` 都是 `{ success, user }` 外層，
/// login 另外帶 `message`。
struct AuthEnvelope: Decodable, Sendable {
    let success: Bool
    let message: String?
    let user: SessionUser
}

struct MeEnvelope: Decodable, Sendable {
    let success: Bool
    let user: SessionUser
}

struct LoginPayload: Encodable, Sendable {
    let email: String
    let password: String
    let rememberMe: Bool
}
