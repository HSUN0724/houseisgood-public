import AppIntents
import Foundation

/// 「用 WOW 挖屋 看我的收藏」
struct ShowFavoritesIntent: AppIntent {
    static let title: LocalizedStringResource = "看收藏"
    static let description = IntentDescription("打開 WOW 挖屋 的收藏清單。")
    static let openAppWhenRun = true

    func perform() async throws -> some IntentResult & ProvidesDialog {
        await MainActor.run {
            DeepLinkRouter.shared.open(.favorites)
        }
        return .result(dialog: "已幫你打開收藏")
    }
}
