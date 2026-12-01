import Foundation

/// 對應 `GET /api/listings/{id}`。Card 的欄位在後端是攤平的，
/// 所以這裡重複宣告一次，而不是靠繼承。
struct ListingDetail: Decodable, Identifiable, Sendable {
    // 與卡片共用
    let id: Int
    let title: String?
    let rent: Int
    let kind: Int
    let rentalType: String?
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
    let renovation: Renovation?
    let delisted: Bool?
    let inferred: Bool?

    // 詳情頁專屬
    let description: String?
    let fullAddress: String?
    let latitude: Double?
    let longitude: Double?
    let approximate: Bool?
    let uploadDate: String?
    let rentalPeriod: String?
    let deposit: String?
    let managementFee: String?
    let waterFee: String?
    let electricityFee: String?
    let rentIncludes: String?
    let serviceFee: String?
    let parkingFee: String?
    let mrtStation: Station?
    let busStop: Station?
    let radar: RadarData?
    let images: [Picture]
    let furniturePresent: [String: Bool]?
    let listingFacilities: [String]?
    let equipmentFacilities: [String]?

    struct Picture: Decodable, Sendable, Identifiable {
        let position: Int
        let url: String?
        var id: Int { position }
        var imageURL: URL? { url.flatMap(URL.init(string:)) }
    }

    struct Station: Decodable, Sendable {
        let name: String?
        let distanceM: Int?
    }

    var imageURLs: [URL] {
        images.compactMap(\.imageURL)
    }

    var areaText: String? {
        guard let areaPing else { return nil }
        return String(format: "%.1f 坪", areaPing)
    }

    var layoutText: String {
        var parts: [String] = []
        if let bedrooms { parts.append("\(bedrooms) 房") }
        if let livingRooms { parts.append("\(livingRooms) 廳") }
        if let bathrooms { parts.append("\(bathrooms) 衛") }
        return parts.joined(separator: " ")
    }
}

struct RadarData: Decodable, Sendable {
    let cohort: Cohort
    let axes: [RadarAxis]

    struct Cohort: Decodable, Sendable {
        let label: String
        let sampleSize: Int?
        let fallback: Bool?
    }
}

struct RadarAxis: Decodable, Sendable, Identifiable {
    let key: String
    let label: String
    let value: Double?
    let score: Double?
    let better: String?
    var id: String { key }
}

/// `GET /api/favorites` 的外層。
struct FavoriteList: Decodable, Sendable {
    let items: [ListingCard]
}

/// 多數會員流程只回 `{ success, message }`。
struct MessageResponse: Decodable, Sendable {
    let success: Bool?
    let message: String?
}
