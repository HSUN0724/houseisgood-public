import Foundation

/// 個人化排名的請求契約（對應後端 `SearchPreferences`）。
struct SearchPreferences: Codable, Sendable, Equatable {
    var version: Int = 1
    var priorities: [PriorityCondition] = []

    var isEmpty: Bool { priorities.isEmpty }
}

struct PriorityCondition: Codable, Sendable, Equatable, Identifiable {
    var key: String
    var threshold: Int?

    var id: String { key }
}

/// 排名結果附在卡片上的摘要，只用來顯示分數徽章。
struct RankSummary: Decodable, Sendable, Hashable {
    let finalScore: Double
    let basicScore: Double?
    let priorityScore: Double?
    let coverage: Double?
    let reliable: Bool?
}
