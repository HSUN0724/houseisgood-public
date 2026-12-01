import Foundation

/// 對應 `GET /api/meta`：行政區與各種對照表。
struct Meta: Decodable, Sendable {
    let districts: [String]
    let rentalTypes: [String: String]
    let furniture: [String: String]
    let amenities: [String: String]
    let renovationTiers: [String: String]?
    let basicItemKeys: [String]?
}
