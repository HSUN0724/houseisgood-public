import Foundation

/// 篩選條件，欄位與後端 `SearchRequest` 對齊。
/// 一律用 optional／空陣列表示「不限」，由 `Encodable` 直接送出。
struct SearchCriteria: Encodable, Sendable, Equatable {
    var rentMin: Int?
    var rentMax: Int?
    var rentalTypes: [Int] = []
    var districts: [String] = []
    var bedrooms: Int?
    var livingRooms: Int?
    var bathrooms: Int?
    var areaMin: Double?
    var areaMax: Double?
    var furniture: [Condition] = []
    var amenities: [Condition] = []
    var renovationTiers: [String] = []
    var keywords: [String] = []
    var sortBy: SortOption = .relevance
    var bounds: MapBounds?
    var page: Int = 1
    var pageSize: Int = 18

    enum SortOption: String, Encodable, Sendable {
        case relevance
        case updatedAtDesc = "updated_at_desc"
    }

    /// `furniture` 與 `amenities` 共用同一種形狀：`{ label, role }`。
    struct Condition: Codable, Sendable, Hashable {
        let label: String
        var role: Role
    }

    enum Role: String, Codable, Sendable, CaseIterable {
        case required
        case preferred
    }
}

/// 對應 `POST /api/search`。
struct SearchResponse: Decodable, Sendable {
    let items: [ListingCard]
    let total: Int
    let page: Int
    let pageSize: Int
}

/// 地圖可視範圍；台北不跨 180 度經線，west < east。
struct MapBounds: Codable, Sendable, Equatable {
    var north: Double
    var south: Double
    var east: Double
    var west: Double
}

/// 對應 `POST /api/search/map`。
struct MapSearchResponse: Decodable, Sendable {
    let markers: [MapMarker]
    let truncated: Bool
}

struct MapMarker: Decodable, Identifiable, Sendable, Hashable {
    let id: Int
    let latitude: Double
    let longitude: Double
    let rent: Int
    let district: String
    let areaPing: Double?
    let rentalType: String?
    let imageUrl: String?
    let amenities: [String]
    let approximate: Bool

    var imageURL: URL? { imageUrl.flatMap(URL.init(string:)) }
}
