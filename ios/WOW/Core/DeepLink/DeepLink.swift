import Foundation

/// App 對外的 deep link，同時供 Siri／捷徑與 `wow://` URL 使用。
///
/// 支援的形式：
/// ```
/// wow://search?district=大安區&rentMax=25000&bedrooms=3&keyword=電梯
/// wow://listing/31820
/// wow://favorites
/// wow://compare
/// wow://assistant?q=大安區有電梯的套房
/// ```
/// 清單型參數（`district`、`keyword`、`rentalType`）可以用逗號分隔或重複給值。
enum DeepLink: Equatable, Sendable {
    case search(SearchCriteria)
    case listing(Int)
    case favorites
    case compare
    case assistant(String?)

    static let scheme = "wow"
}

extension DeepLink {
    init?(url: URL) {
        guard url.scheme?.lowercased() == Self.scheme,
              let components = URLComponents(url: url, resolvingAgainstBaseURL: false),
              let host = components.host?.lowercased()
        else { return nil }

        let path = components.path
            .split(separator: "/")
            .map { String($0).removingPercentEncoding ?? String($0) }
        let items = components.queryItems ?? []

        switch host {
        case "search":
            var criteria = SearchCriteria()
            criteria.districts = Self.list(items, "district")
            criteria.keywords = Self.list(items, "keyword")
            criteria.rentalTypes = Self.list(items, "rentalType").compactMap(Int.init)
            criteria.rentMin = Self.int(items, "rentMin")
            criteria.rentMax = Self.int(items, "rentMax")
            criteria.bedrooms = Self.int(items, "bedrooms")
            criteria.livingRooms = Self.int(items, "livingRooms")
            criteria.bathrooms = Self.int(items, "bathrooms")
            criteria.areaMin = Self.double(items, "areaMin")
            criteria.areaMax = Self.double(items, "areaMax")
            criteria.renovationTiers = Self.list(items, "renovation")
            if let raw = Self.first(items, "sort"),
               let sort = SearchCriteria.SortOption(rawValue: raw) {
                criteria.sortBy = sort
            }
            if let size = Self.int(items, "pageSize"), size > 0 {
                criteria.pageSize = min(size, 60)
            }
            criteria.page = 1
            self = .search(criteria)

        case "listing":
            guard let raw = path.first ?? Self.first(items, "id"),
                  let id = Int(raw)
            else { return nil }
            self = .listing(id)

        case "favorites":
            self = .favorites

        case "compare":
            self = .compare

        case "assistant":
            self = .assistant(Self.first(items, "q") ?? Self.first(items, "question"))

        default:
            return nil
        }
    }

    // MARK: - Query 解析

    private static func first(_ items: [URLQueryItem], _ name: String) -> String? {
        items
            .first { $0.name == name }?
            .value?
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .nilIfEmpty
    }

    private static func list(_ items: [URLQueryItem], _ name: String) -> [String] {
        items
            .filter { $0.name == name }
            .compactMap(\.value)
            .flatMap { $0.split(separator: ",").map(String.init) }
            .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty }
    }

    private static func int(_ items: [URLQueryItem], _ name: String) -> Int? {
        first(items, name).flatMap(Int.init)
    }

    private static func double(_ items: [URLQueryItem], _ name: String) -> Double? {
        first(items, name).flatMap(Double.init)
    }
}

private extension String {
    var nilIfEmpty: String? { isEmpty ? nil : self }
}
