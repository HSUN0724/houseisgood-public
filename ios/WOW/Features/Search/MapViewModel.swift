import Foundation
import MapKit
import Observation

@MainActor
@Observable
final class MapViewModel {
    private(set) var markers: [MapMarker] = []
    private(set) var truncated = false
    private(set) var hasLoaded = false
    private(set) var isLoading = false
    var errorMessage: String?

    private let service: WOWService

    /// 每次搜尋遞增；只有最後一次的回應可以覆寫畫面。
    /// 使用者放大縮小時常會連續觸發搜尋，若用 `guard !isLoading` 直接
    /// 丟掉新請求，畫面會停在舊範圍的標記（叢集數字看起來就不會變）。
    private var requestID = 0

    init(service: WOWService = .shared) {
        self.service = service
    }

    /// 有選行政區時，先不帶 `bounds` 打一次 map，用標記的外接矩形算出該
    /// 行政區的中心與範圍，讓地圖一進來就定位在選取的行政區。
    /// 沒選行政區（或查不到標記）時回傳 nil，沿用預設的台北視野。
    func locateRegion(for criteria: SearchCriteria) async -> MKCoordinateRegion? {
        var request = criteria
        request.bounds = nil

        guard let response = try? await service.mapMarkers(request),
              !response.markers.isEmpty else { return nil }

        let latitudes = response.markers.map(\.latitude)
        let longitudes = response.markers.map(\.longitude)
        guard let minLat = latitudes.min(), let maxLat = latitudes.max(),
              let minLng = longitudes.min(), let maxLng = longitudes.max() else { return nil }

        // 整區房源共用同一個地理編碼點時外接矩形是 0，給最小視野約 1.3km，
        // 否則鏡頭會貼到最大而看不到街廓。
        let span = MKCoordinateSpan(
            latitudeDelta: min(max((maxLat - minLat) * 1.5, 0.012), 2.0),
            longitudeDelta: min(max((maxLng - minLng) * 1.5, 0.012), 2.0)
        )
        return MKCoordinateRegion(
            center: CLLocationCoordinate2D(
                latitude: (minLat + maxLat) / 2,
                longitude: (minLng + maxLng) / 2
            ),
            span: span
        )
    }

    func search(criteria: SearchCriteria, region: MKCoordinateRegion) async {
        requestID += 1
        let id = requestID
        isLoading = true

        var request = criteria
        request.bounds = MapBounds(
            north: region.center.latitude + region.span.latitudeDelta / 2,
            south: region.center.latitude - region.span.latitudeDelta / 2,
            east: region.center.longitude + region.span.longitudeDelta / 2,
            west: region.center.longitude - region.span.longitudeDelta / 2
        )

        do {
            let response = try await service.mapMarkers(request)
            guard id == requestID else { return }
            markers = response.markers
            truncated = response.truncated
            hasLoaded = true
            errorMessage = nil
        } catch {
            guard id == requestID else { return }
            errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }

        if id == requestID {
            isLoading = false
        }
    }
}
