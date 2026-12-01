import Foundation

/// 對應 `POST /api/compare/personal`。
struct PersonalCompareResponse: Decodable, Sendable {
    let items: [PersonalItem]
    let commonDimensions: [String]
    let excludedDimensions: [ExcludedDimension]
    let rentSummary: RentSummary
    let rankable: Bool
}

struct PersonalItem: Decodable, Identifiable, Sendable {
    let id: Int
    let title: String?
    let rent: Int
    let areaPing: Double?
    let district: String
    let rentalType: String?
    let mrtDistanceM: Int?
    let busDistanceM: Int?
    let bedrooms: Int?
    let livingRooms: Int?
    let bathrooms: Int?
    let floor: Int?
    let totalFloor: Int?
    let imageUrl: String?
    let amenities: [String]
    let renovation: Renovation?

    let scores: PersonalScores
    let quality: PersonalQuality
    let cohort: PersonalCohort?
    let hard: PersonalHard
    let rentContext: PersonalRentContext
    let confirm: [String]

    var imageURL: URL? { imageUrl.flatMap(URL.init(string:)) }

    var layoutText: String {
        var parts: [String] = []
        if let bedrooms { parts.append("\(bedrooms) 房") }
        if let livingRooms { parts.append("\(livingRooms) 廳") }
        if let bathrooms { parts.append("\(bathrooms) 衛") }
        return parts.joined(separator: " ")
    }

    func score(for dimension: String) -> Int? {
        switch dimension {
        case "traffic": return scores.traffic
        case "equipment": return scores.equipment
        case "space": return scores.space
        case "rent_burden": return scores.rentBurden
        default: return nil
        }
    }
}

struct PersonalScores: Decodable, Sendable {
    let traffic: Int?
    let equipment: Int?
    let space: Int?
    let rentBurden: Int?
}

struct PersonalQuality: Decodable, Sendable {
    let score: Int?
    let parts: PersonalQualityParts
}

struct PersonalQualityParts: Decodable, Sendable {
    let space: Int?
    let equipment: Int?
}

struct PersonalCohort: Decodable, Sendable {
    let label: String
    let sampleSize: Int
    let fallback: Bool
}

struct PersonalHard: Decodable, Sendable {
    let status: String
    let checks: [PersonalHardCheck]
}

struct PersonalHardCheck: Decodable, Sendable, Identifiable {
    let key: String
    let label: String
    let status: String
    let evidence: String
    let source: String

    var id: String { key }
}

struct PersonalRentContext: Decodable, Sendable {
    let perPing: Int?
    let cohortPercentile: Int?
}

struct RentSummary: Decodable, Sendable {
    let min: Int?
    let median: Int?
    let max: Int?
    let mixedTypes: Bool
}

struct ExcludedDimension: Decodable, Sendable, Identifiable {
    let key: String
    let label: String
    let reason: String
    let listingIds: [Int]

    var id: String { key }
}

enum CompareDimension {
    static let label: [String: String] = [
        "traffic": "交通便利",
        "equipment": "設備完整",
        "space": "空間舒適",
        "rent_burden": "租金負擔",
    ]

    static func label(_ key: String) -> String {
        label[key] ?? key
    }
}
