import AppIntents
import Foundation

/// Siri 參數用的房源。第一次查詢會先看最近一次搜尋的快取，
/// 沒有才回頭打 `/api/search` 或 `/api/listings/{id}`。
struct ListingEntity: AppEntity, Sendable, Hashable {
    static let typeDisplayRepresentation = TypeDisplayRepresentation(name: "房源")
    static let defaultQuery = ListingEntityQuery()

    let id: Int
    let title: String
    let rent: Int
    let district: String

    /// 朗讀與對話用的名字；`displayRepresentation.title` 是 `LocalizedStringResource`，
    /// 不能在一般字串插值裡直接使用。
    var spokenName: String { title.isEmpty ? "房源 \(id)" : title }

    var displayRepresentation: DisplayRepresentation {
        let name = spokenName
        return DisplayRepresentation(
            title: "\(name)",
            subtitle: "\(district)・\(rent.formatted(.number.grouping(.automatic))) 元"
        )
    }
}

extension ListingEntity {
    init(_ entry: IntentListingCache.Entry) {
        self.init(id: entry.id, title: entry.title, rent: entry.rent, district: entry.district)
    }

    init(_ card: ListingCard) {
        self.init(id: card.id, title: card.title ?? "", rent: card.rent, district: card.district)
    }

    init(_ detail: ListingDetail) {
        self.init(id: detail.id, title: detail.title ?? "", rent: detail.rent, district: detail.district)
    }
}

struct ListingEntityQuery: EntityStringQuery, Sendable {
    private let service: WOWService

    /// `EntityQuery` 要求無參數 init；Siri 用這個。
    init() {
        self.service = .shared
    }

    /// 測試注入用。
    init(service: WOWService) {
        self.service = service
    }

    func entities(for identifiers: [Int]) async throws -> [ListingEntity] {
        let cached = Dictionary(
            IntentListingCache.load().map { ($0.id, $0) },
            uniquingKeysWith: { first, _ in first }
        )
        var result: [ListingEntity] = []
        for id in identifiers {
            if let entry = cached[id] {
                result.append(ListingEntity(entry))
            } else if let detail = try? await service.detail(id: id) {
                result.append(ListingEntity(detail))
            }
        }
        return result
    }

    func entities(matching string: String) async throws -> [ListingEntity] {
        let needle = string.trimmingCharacters(in: .whitespacesAndNewlines)

        if !needle.isEmpty {
            let cached = IntentListingCache.load()
            let hit = cached.filter {
                $0.title.contains(needle) || $0.district.contains(needle)
            }
            if !hit.isEmpty {
                return hit.map(ListingEntity.init)
            }
            if let id = Int(needle) {
                return try await entities(for: [id])
            }
        }

        var criteria = SearchCriteria()
        if !needle.isEmpty {
            criteria.keywords = [needle]
        }
        criteria.page = 1
        criteria.pageSize = SearchIntentMapper.siriPageSize
        let response = try await service.search(criteria)
        return response.items.map(ListingEntity.init)
    }

    func suggestedEntities() async throws -> [ListingEntity] {
        IntentListingCache.load().map(ListingEntity.init)
    }
}
