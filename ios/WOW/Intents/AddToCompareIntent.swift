import AppIntents
import Foundation

/// 「用 WOW 挖屋 把大安區那間加入比較」
///
/// 不需要開 App：比較清單存在本機，寫完直接朗讀結果。
/// 房源可以用講的（最近一次搜尋的結果）或用編號指名。
struct AddToCompareIntent: AppIntent {
    static let title: LocalizedStringResource = "加入比較"
    static let description = IntentDescription("把一間房源加進 WOW 挖屋 的比較清單。")
    static let openAppWhenRun = false

    @Parameter(title: "房源", requestValueDialog: "要把哪一間加入比較？")
    var listing: ListingEntity

    static var parameterSummary: some ParameterSummary {
        Summary("把 \(\.$listing) 加入比較")
    }

    func perform() async throws -> some IntentResult & ProvidesDialog {
        let outcome = await MainActor.run { () -> (added: Bool, count: Int, maximum: Int) in
            let store = CompareStore.shared
            let maximum = CompareStore.maximum
            if store.contains(listing.id) {
                return (false, store.ids.count, maximum)
            }
            guard !store.isFull else {
                return (false, store.ids.count, maximum)
            }
            store.toggle(listing.id)
            return (true, store.ids.count, maximum)
        }

        let name = listing.spokenName
        if outcome.added {
            return .result(dialog: "已把\(name)加入比較，現在有 \(outcome.count) 間。")
        }
        if outcome.count >= outcome.maximum {
            throw IntentError.compareFull
        }
        throw IntentError.alreadyCompared
    }
}
