import Foundation

struct ConversationSummary: Decodable, Identifiable, Sendable {
    let id: Int
    let title: String
    let updatedAt: String
}

struct ConversationList: Decodable, Sendable {
    let items: [ConversationSummary]
}

struct Relaxation: Decodable, Sendable, Identifiable {
    let kind: String
    let description: String

    var id: String { "\(kind)-\(description)" }
}

struct StoredMessage: Decodable, Identifiable, Sendable {
    let id: Int
    let role: String
    let content: String
    let cards: [ListingCard]
    let comparison: [ListingCard]?
    let relaxations: [Relaxation]
    let cardsTotal: Int
}

struct ConversationDetail: Decodable, Sendable {
    let id: Int
    let title: String
    let messages: [StoredMessage]
}

struct ChatResult: Decodable, Sendable {
    let conversationId: Int
    let title: String
    let messages: [StoredMessage]
}

struct MoreCardsResult: Decodable, Sendable {
    let items: [ListingCard]
    let total: Int
    let page: Int
    let pageSize: Int
}

/// SSE 事件；`type` 決定哪些欄位有值。
struct AssistantEvent: Decodable, Sendable {
    let type: String
    let step: String?
    let label: String?
    let detail: String?
    let conversationId: Int?
    let title: String?
    let messages: [StoredMessage]?
}

struct ChatPayload: Encodable, Sendable {
    let conversationId: Int?
    let message: String
    let listingIds: [Int]?
    let criteria: SearchCriteria?

    init(conversationId: Int?, message: String, listingIds: [Int]? = nil, criteria: SearchCriteria? = nil) {
        self.conversationId = conversationId
        self.message = message
        self.listingIds = listingIds
        self.criteria = criteria
    }
}

struct RelaxPayload: Encodable, Sendable {
    let conversationId: Int
    let kind: String
}

struct MorePayload: Encodable, Sendable {
    let conversationId: Int
    let messageId: Int
    let page: Int
}

/// 畫面用的訊息模型：卡片可以再載入更多，所以是可變的。
struct ChatMessageModel: Identifiable, Sendable {
    let id: Int
    var role: String
    var content: String
    var cards: [ListingCard]
    var cardsTotal: Int
    var relaxations: [Relaxation]

    var isUser: Bool { role == "user" }

    init(_ stored: StoredMessage) {
        id = stored.id
        role = stored.role
        content = stored.content
        cards = stored.cards
        cardsTotal = stored.cardsTotal
        relaxations = stored.relaxations
    }

    init(id: Int, role: String, content: String) {
        self.id = id
        self.role = role
        self.content = content
        cards = []
        cardsTotal = 0
        relaxations = []
    }
}
