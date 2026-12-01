import Foundation

/// 對應 `lib/types.ts` 的 `Card`。只宣告 MVP 會用到的欄位；
/// 後端多回傳的鍵會被 Codable 自動忽略。
struct ListingCard: Decodable, Identifiable, Sendable, Hashable {
    let id: Int
    let title: String?
    let rent: Int
    let kind: Int
    let rentalType: String
    let district: String
    let areaPing: Double?
    let bedrooms: Int?
    let livingRooms: Int?
    let bathrooms: Int?
    let floor: Int?
    let totalFloor: Int?
    let mrtDistanceM: Int?
    let busDistanceM: Int?
    let imageUrl: String?
    let imageCount: Int?
    let sourceUrl: String?
    let furniture: [String]
    let amenities: [String]
    let preferredHits: Int?
    let preferredTotal: Int?
    let preferredMatched: [String]?
    let inferred: Bool?
    let renovation: Renovation?
    let nearPlaceName: String?
    let nearPlaceDistanceM: Int?
    let nearPlaceApproximate: Bool?
    let delisted: Bool?
    let updatedAt: String?
    let analysisStatus: String?
    /// 只有 `/api/search/rank` 會回傳。
    let rank: RankSummary?

    var imageURL: URL? {
        guard let imageUrl, !imageUrl.isEmpty else { return nil }
        return URL(string: imageUrl)
    }

    /// 例：`3 房 1 廳 2 衛`，缺值時省略。
    var layoutText: String {
        var parts: [String] = []
        if let bedrooms { parts.append("\(bedrooms) 房") }
        if let livingRooms { parts.append("\(livingRooms) 廳") }
        if let bathrooms { parts.append("\(bathrooms) 衛") }
        return parts.joined(separator: " ")
    }

    var floorText: String? {
        guard let floor else { return nil }
        guard let totalFloor else { return "\(floor) 樓" }
        return "\(floor) / \(totalFloor) 樓"
    }
}

struct Renovation: Decodable, Sendable, Hashable {
    let tier: String
    let label: String
    let confidence: Double?
}
