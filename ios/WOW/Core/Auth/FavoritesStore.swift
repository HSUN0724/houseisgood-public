import Foundation
import Observation

/// 收藏清單的單一來源。登入後由伺服器載入，切換時同步更新本機狀態。
@MainActor
@Observable
final class FavoritesStore {
    static let shared = FavoritesStore()

    private(set) var items: [ListingCard] = []
    private(set) var ids: Set<Int> = []
    private(set) var isLoading = false
    private(set) var isLoaded = false
    var errorMessage: String?

    private let service: WOWService

    init(service: WOWService = .shared) {
        self.service = service
    }

    func isFavorite(_ id: Int) -> Bool {
        ids.contains(id)
    }

    func refresh() async {
        guard !isLoading else { return }
        isLoading = true
        defer { isLoading = false }

        do {
            let list = try await service.favorites()
            items = list
            ids = Set(list.map(\.id))
            isLoaded = true
            errorMessage = nil
        } catch let error as APIError where error.isUnauthorized {
            clear()
        } catch {
            errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }
    }

    /// 需要登入；401 會往上拋，讓呼叫端決定要不要開登入頁。
    func toggle(_ card: ListingCard) async throws {
        if ids.contains(card.id) {
            try await service.removeFavorite(id: card.id)
            ids.remove(card.id)
            items.removeAll { $0.id == card.id }
        } else {
            try await service.addFavorite(id: card.id)
            ids.insert(card.id)
            items.insert(card, at: 0)
        }
        isLoaded = true
        errorMessage = nil
    }

    func clear() {
        items = []
        ids = []
        isLoaded = false
    }
}
