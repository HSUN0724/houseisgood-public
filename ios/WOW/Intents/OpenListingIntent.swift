import AppIntents
import Foundation

/// 「用 WOW 挖屋 打開 大安區三房」
///
/// 直接切到詳情頁；房源可以由最近一次搜尋的結果指名，
/// 也可以講「31820」這種編號。
struct OpenListingIntent: AppIntent {
    static let title: LocalizedStringResource = "打開房源"
    static let description = IntentDescription("在 WOW 挖屋 裡打開指定房源的詳情頁。")
    /// 需要畫面，所以要進 App。
    static let openAppWhenRun = true

    @Parameter(title: "房源", requestValueDialog: "要打開哪一間？")
    var listing: ListingEntity

    static var parameterSummary: some ParameterSummary {
        Summary("打開 \(\.$listing)")
    }

    func perform() async throws -> some IntentResult & ProvidesDialog {
        await MainActor.run {
            DeepLinkRouter.shared.open(.listing(listing.id))
        }
        return .result(dialog: "正在打開\(listing.spokenName)")
    }
}
