import Foundation
import Observation

@MainActor
@Observable
final class HomeViewModel {
    private(set) var cards: [ListingCard] = []
    private(set) var meta: Meta?
    private(set) var isLoading = false
    private(set) var hasLoaded = false
    var errorMessage: String?

    private let service: WOWService

    init(service: WOWService = .shared) {
        self.service = service
    }

    func load(force: Bool = false) async {
        guard !isLoading else { return }
        if hasLoaded && !force { return }

        isLoading = true
        defer { isLoading = false }

        async let metaResult: Meta? = try? service.meta()
        async let cardsResult: [ListingCard]? = try? service.recommended()
        let (meta, cards) = await (metaResult, cardsResult)

        if let meta {
            self.meta = meta
        }
        if let cards {
            self.cards = cards
            errorMessage = nil
            hasLoaded = true
        } else {
            errorMessage = "無法載入精選房源，請確認網路後重試"
        }
    }
}
