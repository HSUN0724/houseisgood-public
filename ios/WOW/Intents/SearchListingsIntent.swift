import AppIntents
import Foundation

/// 「用 WOW 挖屋 找大安區兩萬五以下的房子」
struct SearchListingsIntent: AppIntent {
    static let title: LocalizedStringResource = "找房"
    static let description = IntentDescription("用行政區、租金上限與房數找房。")
    static let openAppWhenRun = false

    @Parameter(title: "行政區")
    var district: DistrictEntity?

    @Parameter(title: "租金上限（元）")
    var rentMax: Int?

    @Parameter(title: "房數")
    var bedrooms: Int?

    @Parameter(title: "關鍵字")
    var keyword: String?

    private let service: WOWService

    init() {
        self.service = .shared
    }

    init(service: WOWService) {
        self.service = service
    }

    static var parameterSummary: some ParameterSummary {
        Summary("找 \(\.$district) 的房子") {
            \.$rentMax
            \.$bedrooms
            \.$keyword
        }
    }

    func perform() async throws -> some IntentResult & ProvidesDialog {
        let criteria = SearchIntentMapper.makeCriteria(
            district: district,
            rentMax: rentMax,
            bedrooms: bedrooms,
            keyword: keyword
        )

        let response: SearchResponse
        do {
            response = try await service.search(criteria)
        } catch {
            throw IntentError.network
        }

        // 記住這次結果，「把第一個加入比較」才有東西可以指。
        IntentListingCache.save(response.items)
        return .result(dialog: "\(ListingDigest.summary(response.items, total: response.total))")
    }
}
