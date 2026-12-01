import Foundation

/// Siri／捷徑會朗讀 `errorDescription`，所以錯誤訊息一律寫成可以直接唸出來的一句話。
enum IntentError: LocalizedError, Sendable {
    case needsLogin
    case network
    case notFound
    case compareFull
    case alreadyCompared
    case timeout
    case empty(String)

    var errorDescription: String? {
        switch self {
        case .needsLogin:
            return "請先在 WOW 挖屋 登入，才能使用這個功能。"
        case .network:
            return "網路好像不太穩，請稍後再試一次。"
        case .notFound:
            return "找不到這間房源。"
        case .compareFull:
            return "比較清單最多 4 間，先清掉一間再試。"
        case .alreadyCompared:
            return "這間已經在比較清單了。"
        case .timeout:
            return "這題需要想一下，先幫你打開 WOW 貓。"
        case .empty(let message):
            return message
        }
    }
}

/// 把 intent 的參數轉成後端認得的 `SearchCriteria`。
///
/// 抽成純函式是為了能單獨測試：不碰網路、不碰 UI。
enum SearchIntentMapper {
    static let siriPageSize = 5

    static func makeCriteria(
        district: DistrictEntity?,
        rentMax: Int?,
        bedrooms: Int?,
        keyword: String?
    ) -> SearchCriteria {
        var criteria = SearchCriteria()
        if let district {
            criteria.districts = [district.id]
        }
        if let rentMax, rentMax > 0 {
            criteria.rentMax = rentMax
        }
        if let bedrooms, bedrooms > 0 {
            criteria.bedrooms = bedrooms
        }
        if let keyword {
            let trimmed = keyword.trimmingCharacters(in: .whitespacesAndNewlines)
            if !trimmed.isEmpty {
                criteria.keywords = [trimmed]
            }
        }
        criteria.page = 1
        criteria.pageSize = siriPageSize
        return criteria
    }
}

/// 朗讀用的房源摘要。Siri 的對話愈短愈好，所以最多講 3 間。
enum ListingDigest {
    static let spokenLimit = 3

    static func line(for card: ListingCard) -> String {
        line(
            district: card.district,
            rent: card.rent,
            layout: card.layoutText,
            areaPing: card.areaPing
        )
    }

    static func line(for entity: ListingEntity) -> String {
        line(district: entity.district, rent: entity.rent, layout: "", areaPing: nil)
    }

    static func summary(_ cards: [ListingCard], total: Int) -> String {
        guard !cards.isEmpty else {
            return "找不到符合的房源，要不要放寬條件？"
        }
        let spoken = cards.prefix(spokenLimit).enumerated().map { index, card in
            "第 \(index + 1) 間，\(line(for: card))"
        }
        return "共 \(total) 間。\(spoken.joined(separator: "；"))。"
    }

    // MARK: - Private

    private static func line(
        district: String,
        rent: Int,
        layout: String,
        areaPing: Double?
    ) -> String {
        var parts: [String] = []
        if !district.isEmpty {
            parts.append(district)
        }
        parts.append("\(rent.formatted(.number.grouping(.automatic))) 元")
        if !layout.isEmpty {
            parts.append(layout)
        }
        if let areaPing {
            parts.append("\(areaPing.formatted(.number.precision(.fractionLength(0...1)))) 坪")
        }
        return parts.joined(separator: "，")
    }
}

/// 最近一次語音搜尋的結果，供「把第一個加入比較」這類說法指名房源。
///
/// 只存在本機 `UserDefaults`，不影響 App 內其他狀態。
enum IntentListingCache {
    static let key = "intent_last_listings"
    static let limit = 5

    struct Entry: Codable, Sendable, Hashable {
        let id: Int
        let title: String
        let rent: Int
        let district: String
    }

    static func save(_ cards: [ListingCard], limit: Int = IntentListingCache.limit) {
        let entries = cards.prefix(limit).map {
            Entry(id: $0.id, title: $0.title ?? "", rent: $0.rent, district: $0.district)
        }
        guard !entries.isEmpty, let data = try? JSONEncoder().encode(entries) else { return }
        UserDefaults.standard.set(data, forKey: key)
    }

    static func load() -> [Entry] {
        guard let data = UserDefaults.standard.data(forKey: key),
              let entries = try? JSONDecoder().decode([Entry].self, from: data)
        else { return [] }
        return entries
    }

    static func clear() {
        UserDefaults.standard.removeObject(forKey: key)
    }
}

/// 讓 intent 可以在指定秒數後放棄；Siri 的等待時間比一般請求短很多。
func withIntentTimeout<T: Sendable>(
    seconds: Double,
    operation: @escaping @Sendable () async throws -> T
) async throws -> T {
    try await withThrowingTaskGroup(of: T.self) { group in
        group.addTask { try await operation() }
        group.addTask {
            try await Task.sleep(nanoseconds: UInt64(seconds * 1_000_000_000))
            throw IntentError.timeout
        }
        defer { group.cancelAll() }
        guard let value = try await group.next() else { throw IntentError.timeout }
        return value
    }
}
