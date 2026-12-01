import Foundation

/// 把 APIClient 的通用 HTTP 能力包成這個 App 會用到的端點。
struct WOWService: Sendable {
    static let shared = WOWService()

    private let client: APIClient

    init(client: APIClient = .shared) {
        self.client = client
    }

    func meta() async throws -> Meta {
        try await client.get("meta")
    }

    func search(_ criteria: SearchCriteria) async throws -> SearchResponse {
        try await client.post("search", body: criteria)
    }

    /// 首頁「精選房源」：與前端 `app/page.tsx` 相同，標準裝潢、8 筆。
    func recommended() async throws -> [ListingCard] {
        var criteria = SearchCriteria()
        criteria.page = 1
        criteria.pageSize = 8
        criteria.renovationTiers = ["standard"]
        return try await search(criteria).items
    }

    func ranked(_ criteria: SearchCriteria, preferences: SearchPreferences) async throws -> SearchResponse {
        try await client.post("search/rank", body: RankedRequest(criteria: criteria, preferences: preferences))
    }

    func mapMarkers(_ criteria: SearchCriteria) async throws -> MapSearchResponse {
        try await client.post("search/map", body: criteria)
    }

    func compare(ids: [Int]) async throws -> [ListingCard] {
        let response: CompareResponse = try await client.post("compare", body: ComparePayload(listingIds: ids))
        return response.items
    }

    func personalCompare(ids: [Int], criteria: SearchCriteria? = nil) async throws -> PersonalCompareResponse {
        try await client.post(
            "compare/personal",
            body: PersonalComparePayload(listingIds: ids, criteria: criteria)
        )
    }

    func detail(id: Int) async throws -> ListingDetail {
        try await client.get("listings/\(id)")
    }

    func favorites() async throws -> [ListingCard] {
        let response: FavoriteList = try await client.get("favorites")
        return response.items
    }

    func addFavorite(id: Int) async throws {
        let _: OKResponse = try await client.put("favorites/\(id)")
    }

    func removeFavorite(id: Int) async throws {
        let _: OKResponse = try await client.delete("favorites/\(id)")
    }

    // MARK: - AI 助手

    func assistantStream(_ payload: ChatPayload) -> AsyncThrowingStream<AssistantEvent, Error> {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        guard let data = try? encoder.encode(payload) else {
            return AsyncThrowingStream { $0.finish(throwing: APIError.invalidResponse) }
        }
        return client.eventStream("assistant/chat", body: data)
    }

    /// Siri 用：把 SSE 串流收斂成最後一則助手訊息。
    ///
    /// 串流本身不適合直接朗讀，所以等到 `type == "result"` 才取內容；
    /// 中途的 `status` 只用來確認連線還活著。
    func assistantAnswer(_ message: String) async throws -> String {
        let stream = assistantStream(ChatPayload(conversationId: nil, message: message))
        var answer: String?
        for try await event in stream {
            switch event.type {
            case "result":
                if let stored = event.messages,
                   let last = stored.last(where: { $0.role == "assistant" }),
                   !last.content.isEmpty {
                    answer = last.content
                }
            case "error":
                throw IntentError.empty(event.detail ?? "WOW 貓暫時無法回覆，請稍後再試。")
            default:
                continue
            }
        }
        guard let answer else {
            throw IntentError.empty("WOW 貓沒有給出回覆，請稍後再試。")
        }
        return answer
    }

    func conversations() async throws -> [ConversationSummary] {
        let response: ConversationList = try await client.get("conversations")
        return response.items
    }

    func conversation(id: Int) async throws -> ConversationDetail {
        try await client.get("conversations/\(id)")
    }

    func deleteConversation(id: Int) async throws {
        let _: MessageResponse = try await client.delete("conversations/\(id)")
    }

    func relax(conversationId: Int, kind: String) async throws -> ChatResult {
        try await client.post(
            "assistant/relax",
            body: RelaxPayload(conversationId: conversationId, kind: kind)
        )
    }

    func moreCards(conversationId: Int, messageId: Int, page: Int) async throws -> MoreCardsResult {
        try await client.post(
            "assistant/more",
            body: MorePayload(conversationId: conversationId, messageId: messageId, page: page)
        )
    }

    // MARK: - 會員流程

    func sendRegisterCode(email: String) async throws -> MessageResponse {
        try await client.post("register/send-code", body: EmailPayload(email: email))
    }

    func verifyRegisterCode(email: String, code: String) async throws -> MessageResponse {
        try await client.post("register/verify-code", body: VerifyCodePayload(email: email, code: code))
    }

    func register(
        nickname: String,
        email: String,
        password: String,
        confirmPassword: String,
        agreeTerms: Bool
    ) async throws -> MessageResponse {
        try await client.post(
            "register",
            body: RegisterPayload(
                nickname: nickname,
                email: email,
                password: password,
                confirmPassword: confirmPassword,
                agreeTerms: agreeTerms,
                isLandlord: false
            )
        )
    }

    func forgotPassword(email: String) async throws -> MessageResponse {
        try await client.post("forgot-password", body: EmailPayload(email: email))
    }

    func resetPassword(token: String, newPassword: String, confirmPassword: String) async throws -> MessageResponse {
        try await client.post(
            "reset-password",
            body: ResetPasswordPayload(
                token: token,
                newPassword: newPassword,
                confirmPassword: confirmPassword
            )
        )
    }

    private struct ComparePayload: Encodable, Sendable {
        let listingIds: [Int]
    }

    private struct CompareResponse: Decodable, Sendable {
        let items: [ListingCard]
    }

    private struct PersonalComparePayload: Encodable, Sendable {
        let listingIds: [Int]
        let criteria: SearchCriteria?
    }

    private struct RankedRequest: Encodable, Sendable {
        let criteria: SearchCriteria
        let preferences: SearchPreferences
    }

    private struct EmailPayload: Encodable, Sendable {
        let email: String
    }

    private struct VerifyCodePayload: Encodable, Sendable {
        let email: String
        let code: String
    }

    private struct RegisterPayload: Encodable, Sendable {
        let nickname: String
        let email: String
        let password: String
        let confirmPassword: String
        let agreeTerms: Bool
        let isLandlord: Bool
    }

    private struct ResetPasswordPayload: Encodable, Sendable {
        let token: String
        let newPassword: String
        let confirmPassword: String
    }

    private struct OKResponse: Decodable, Sendable {
        let ok: Bool
    }
}
