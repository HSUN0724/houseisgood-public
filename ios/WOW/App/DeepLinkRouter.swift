import Foundation
import Observation

/// 把外部進來的 deep link 排進佇列，由 `RootView` 決定要切 tab 還是開頁面。
///
/// Siri／捷徑走 `open(_:)`，`wow://` URL 走 `open(_ url:)`，兩條路都收斂到
/// 同一個 `pending`，畫面端只需要監看一個值。
@MainActor
@Observable
final class DeepLinkRouter {
    static let shared = DeepLinkRouter()

    private(set) var pending: DeepLink?

    private init() {}

    func open(_ link: DeepLink) {
        pending = link
    }

    func open(_ url: URL) {
        guard let link = DeepLink(url: url) else { return }
        pending = link
    }

    /// 取出後清空；重複呼叫不會拿到同一筆。
    func consume() -> DeepLink? {
        defer { pending = nil }
        return pending
    }
}
