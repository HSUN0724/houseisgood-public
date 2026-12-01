import Foundation

/// 對應前端 `lib/search-rank.ts` 的 PRIORITY_OPTIONS。
struct PriorityOption: Identifiable, Sendable {
    enum Kind: Sendable {
        case boolean
        case distance
        case quantity
        case floor
        case area
    }

    let key: String
    let label: String
    let hint: String
    let kind: Kind
    var thresholds: [Int] = []
    var defaultThreshold: Int?
    var thresholdLabels: [Int: String] = [:]

    var id: String { key }

    func thresholdLabel(_ value: Int) -> String {
        if let label = thresholdLabels[value] { return label }
        switch kind {
        case .distance: return "\(value) m 內"
        case .floor: return "\(value) 樓以上"
        case .quantity: return "至少 \(value)"
        case .area: return "\(value) 坪以上"
        case .boolean: return ""
        }
    }
}

enum PriorityCatalog {
    static let all: [PriorityOption] = [
        PriorityOption(
            key: "elevator",
            label: "有電梯",
            hint: "591 標示有電梯；未標示不代表沒有。",
            kind: .boolean
        ),
        PriorityOption(
            key: "mrt_500",
            label: "近捷運",
            hint: "選擇最近捷運站的距離範圍。",
            kind: .distance,
            thresholds: [300, 500, 700, 1000],
            defaultThreshold: 500
        ),
        PriorityOption(
            key: "bus_500",
            label: "離公車站近",
            hint: "選擇最近公車站牌的距離範圍。",
            kind: .distance,
            thresholds: [100, 200, 300, 500],
            defaultThreshold: 300
        ),
        PriorityOption(
            key: "area",
            label: "房屋坪數",
            hint: "選擇偏好的坪數區間；落在區間內會優先推薦。",
            kind: .area,
            thresholds: [0, 10, 20, 30, 40, 50],
            defaultThreshold: 20,
            thresholdLabels: [
                0: "10 坪以下",
                10: "10–20 坪",
                20: "20–30 坪",
                30: "30–40 坪",
                40: "40–50 坪",
                50: "50 坪以上",
            ]
        ),
        PriorityOption(
            key: "bathrooms",
            label: "衛浴較多",
            hint: "至少幾間衛浴；預設 1 間。",
            kind: .quantity,
            thresholds: Array(1...5),
            defaultThreshold: 1,
            thresholdLabels: [1: "至少 1 間", 2: "至少 2 間", 3: "至少 3 間", 4: "至少 4 間", 5: "至少 5 間"]
        ),
        PriorityOption(
            key: "bedrooms",
            label: "房間較多",
            hint: "至少幾間臥室；預設 2 間。",
            kind: .quantity,
            thresholds: Array(1...5),
            defaultThreshold: 2,
            thresholdLabels: [1: "至少 1 間", 2: "至少 2 間", 3: "至少 3 間", 4: "至少 4 間", 5: "至少 5 間"]
        ),
        PriorityOption(
            key: "living_rooms",
            label: "客廳數量",
            hint: "至少幾間客廳；預設 1 間。",
            kind: .quantity,
            thresholds: Array(1...5),
            defaultThreshold: 1,
            thresholdLabels: [1: "至少 1 間", 2: "至少 2 間", 3: "至少 3 間", 4: "至少 4 間", 5: "至少 5 間"]
        ),
        PriorityOption(
            key: "high_floor",
            label: "喜歡高樓層",
            hint: "至少幾樓；樓層比例會作為相對優勢。",
            kind: .floor,
            thresholds: Array(1...10),
            defaultThreshold: 3,
            thresholdLabels: [3: "3 樓以上", 5: "5 樓以上", 8: "8 樓以上", 10: "10 樓以上"]
        ),
        PriorityOption(
            key: "parking",
            label: "有停車位",
            hint: "591 標示有車位；未標示不代表沒有。",
            kind: .boolean
        ),
    ]

    static func option(for key: String) -> PriorityOption? {
        all.first { $0.key == key }
    }
}

/// 偏好存在本機；與前端使用同一個 key 名稱，方便對照。
enum PreferencesStore {
    private static let key = "search_rank_preferences_v1"

    static func load() -> SearchPreferences {
        guard
            let data = UserDefaults.standard.data(forKey: key),
            let preferences = try? JSONDecoder().decode(SearchPreferences.self, from: data)
        else {
            return SearchPreferences()
        }
        return preferences
    }

    static func save(_ preferences: SearchPreferences) {
        guard let data = try? JSONEncoder().encode(preferences) else { return }
        UserDefaults.standard.set(data, forKey: key)
    }
}
