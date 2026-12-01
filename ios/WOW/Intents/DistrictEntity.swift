import AppIntents
import Foundation

/// Siri 參數用的行政區。清單沿用首頁的 `HomeDistrictCatalog`，
/// 與網頁 `districts-by-city.ts` 同一份順序。
struct DistrictEntity: AppEntity, Sendable, Hashable {
    static let typeDisplayRepresentation = TypeDisplayRepresentation(name: "行政區")
    static let defaultQuery = DistrictQuery()

    /// 直接用行政區名稱當識別碼，後端 `districts` 也是吃名稱。
    let id: String

    var displayRepresentation: DisplayRepresentation {
        DisplayRepresentation(title: "\(id)")
    }
}

struct DistrictQuery: EntityStringQuery, Sendable {
    func entities(for identifiers: [String]) async throws -> [DistrictEntity] {
        identifiers.map(DistrictEntity.init(id:))
    }

    func entities(matching string: String) async throws -> [DistrictEntity] {
        let needle = string.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !needle.isEmpty else { return Self.allEntities() }

        let matched = HomeDistrictCatalog.all.filter { district in
            district.contains(needle)
                || needle.contains(district.replacingOccurrences(of: "區", with: ""))
        }
        // 認不出來時把完整清單交回 Siri，讓它再問一次而不是直接失敗。
        return (matched.isEmpty ? HomeDistrictCatalog.all : matched)
            .map(DistrictEntity.init(id:))
    }

    func suggestedEntities() async throws -> [DistrictEntity] {
        Self.allEntities()
    }

    private static func allEntities() -> [DistrictEntity] {
        HomeDistrictCatalog.all.map(DistrictEntity.init(id:))
    }
}
