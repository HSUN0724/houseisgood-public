import Foundation
import Observation

@MainActor
@Observable
final class SearchViewModel {
    var criteria: SearchCriteria
    private(set) var items: [ListingCard] = []
    private(set) var total = 0
    private(set) var meta: Meta?
    private(set) var isLoading = false
    private(set) var isLoadingMore = false
    private(set) var hasLoaded = false
    private(set) var preferences: SearchPreferences = PreferencesStore.load()
    var errorMessage: String?

    private var currentPage = 0
    private let service: WOWService

    init(
        initialDistrict: String? = nil,
        initialKeyword: String? = nil,
        districts: [String] = [],
        initialCriteria: SearchCriteria? = nil,
        service: WOWService = .shared
    ) {
        if var criteria = initialCriteria {
            // 深層連結帶來的完整條件優先；`districts` 只在使用者另外指定時覆蓋。
            if !districts.isEmpty {
                criteria.districts = districts
            }
            self.criteria = criteria
        } else {
            var criteria = SearchCriteria()
            if !districts.isEmpty {
                criteria.districts = districts
            } else if let initialDistrict {
                criteria.districts = [initialDistrict]
            }
            if let initialKeyword, !initialKeyword.isEmpty {
                criteria.keywords = [initialKeyword]
            }
            self.criteria = criteria
        }
        self.service = service
    }

    var hasMore: Bool {
        items.count < total
    }

    /// 有勾選任何排名偏好時改走 `/api/search/rank`。
    var isRanking: Bool {
        !preferences.isEmpty
    }

    /// 顯示在篩選按鈕上的小紅點數字。
    var appliedCount: Int {
        var count = 0
        if criteria.rentMin != nil || criteria.rentMax != nil { count += 1 }
        if !criteria.rentalTypes.isEmpty { count += 1 }
        if !criteria.districts.isEmpty { count += 1 }
        if criteria.bedrooms != nil || criteria.livingRooms != nil || criteria.bathrooms != nil { count += 1 }
        if criteria.areaMin != nil || criteria.areaMax != nil { count += 1 }
        if !criteria.furniture.isEmpty { count += 1 }
        if !criteria.amenities.isEmpty { count += 1 }
        if !criteria.renovationTiers.isEmpty { count += 1 }
        if !criteria.keywords.isEmpty { count += 1 }
        return count
    }

    func loadMeta() async {
        guard meta == nil else { return }
        meta = try? await service.meta()
    }

    func search() async {
        guard !isLoading else { return }
        isLoading = true
        defer { isLoading = false }

        var request = criteria
        request.page = 1
        do {
            let response = try await isRanking
                ? await service.ranked(request, preferences: preferences)
                : service.search(request)
            items = response.items
            total = response.total
            currentPage = response.page
            criteria.page = response.page
            errorMessage = nil
            hasLoaded = true
        } catch {
            errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }
    }

    func loadMore() async {
        guard !isLoading, !isLoadingMore, hasMore else { return }
        isLoadingMore = true
        defer { isLoadingMore = false }

        var request = criteria
        request.page = currentPage + 1
        do {
            let response = try await isRanking
                ? await service.ranked(request, preferences: preferences)
                : service.search(request)
            // 避免重複（後端在條件變動時可能回同一頁）。
            let existing = Set(items.map(\.id))
            items.append(contentsOf: response.items.filter { !existing.contains($0.id) })
            total = response.total
            currentPage = response.page
        } catch {
            errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }
    }

    func updatePreferences(_ newPreferences: SearchPreferences) async {
        preferences = newPreferences
        PreferencesStore.save(newPreferences)
        await search()
    }

    func apply(_ newCriteria: SearchCriteria) async {
        criteria = newCriteria
        await search()
    }

    func clearFilters() async {
        var reset = SearchCriteria()
        reset.keywords = criteria.keywords
        reset.sortBy = criteria.sortBy
        await apply(reset)
    }
}
