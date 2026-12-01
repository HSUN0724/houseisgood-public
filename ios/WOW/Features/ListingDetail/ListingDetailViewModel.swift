import Foundation
import Observation

@MainActor
@Observable
final class ListingDetailViewModel {
    private(set) var detail: ListingDetail?
    private(set) var meta: Meta?
    private(set) var isLoading = false
    var errorMessage: String?

    private let service: WOWService

    init(service: WOWService = .shared) {
        self.service = service
    }

    func load(id: Int, force: Bool = false) async {
        guard !isLoading else { return }
        if detail != nil && !force { return }

        isLoading = true
        defer { isLoading = false }

        async let detailResult: ListingDetail? = try? service.detail(id: id)
        async let metaResult: Meta? = try? service.meta()
        let (detail, meta) = await (detailResult, metaResult)

        if let detail {
            self.detail = detail
            errorMessage = nil
        } else {
            errorMessage = "找不到這筆房源，可能已下架"
        }
        if let meta {
            self.meta = meta
        }
    }

    func furnitureLabel(_ key: String) -> String {
        meta?.furniture[key] ?? key
    }

    func amenityKey(for label: String) -> String? {
        meta?.amenities.first { $0.value == label }?.key
    }
}
