import MapKit
import SwiftUI

/// 地圖模式：標記只回傳畫圖需要的欄位，點擊標記顯示預覽卡。
struct MapSearchView: View {
    let criteria: SearchCriteria
    /// 由外層控制目前是否顯示；用來在重新顯示時才補查詢，避免藏在列表底下時偷打 API。
    var isVisible: Bool = true

    @State private var model = MapViewModel()
    @State private var position: MapCameraPosition = .region(Self.taipeiRegion)
    @State private var region: MKCoordinateRegion = MapSearchView.taipeiRegion
    @State private var selected: MapMarker?
    @State private var stackedCluster: MapCluster?
    @State private var searchTask: Task<Void, Never>?
    @State private var hasSearched = false
    @State private var lastCriteria: SearchCriteria?
    /// 用來判斷「行政區變了」才重新定位鏡頭；其他篩選變動只重查標記。
    @State private var lastDistricts: [String] = []

    private static let taipeiRegion = MKCoordinateRegion(
        center: CLLocationCoordinate2D(latitude: 25.0478, longitude: 121.5170),
        span: MKCoordinateSpan(latitudeDelta: 0.09, longitudeDelta: 0.09)
    )

    var body: some View {
        ZStack(alignment: .bottom) {
            Map(position: $position) {
                ForEach(clusters) { cluster in
                    Annotation("", coordinate: cluster.coordinate) {
                        if cluster.markers.count == 1, let marker = cluster.markers.first {
                            rentPill(marker)
                                .onTapGesture { selected = marker }
                        } else {
                            clusterPill(cluster)
                                .onTapGesture {
                                    if canSplit(cluster) {
                                        zoom(into: cluster)
                                    } else {
                                        // 多筆房源共用同一個地理編碼點，再放大也拆不開。
                                        stackedCluster = cluster
                                    }
                                }
                        }
                    }
                }
            }
            .mapStyle(.standard(pointsOfInterest: .excludingAll))
            .mapControls {
                MapCompass()
                MapScaleView()
            }
            .onMapCameraChange(frequency: .onEnd) { context in
                let previous = region
                region = context.region
                // 程式設定鏡頭（例如依行政區定位）時 MapKit 也會回報一次；
                // 範圍沒變就不必再打一次 API。
                guard !isSameRegion(previous, context.region) else { return }
                scheduleSearch()
            }
            .ignoresSafeArea(edges: .bottom)

            overlays
        }
        .task {
            guard !hasSearched else { return }
            hasSearched = true
            lastCriteria = criteria
            lastDistricts = criteria.districts
            await reload(criteria: criteria, recenter: true)
            #if DEBUG
            // 驗收用：`-WOWMapClusterSheet YES` 直接開啟標記最多的叢集清單。
            if UserDefaults.standard.bool(forKey: "WOWMapClusterSheet"),
               let cluster = clusters.max(by: { $0.markers.count < $1.markers.count }) {
                stackedCluster = cluster
            }
            #endif
        }
        .onDisappear {
            searchTask?.cancel()
        }
        .sheet(item: $stackedCluster) { cluster in
            ClusterListingSheet(cluster: cluster)
                .presentationDetents([.medium, .large])
                .presentationDragIndicator(.visible)
        }
        .onChange(of: criteria) { _, newValue in
            guard isVisible, hasSearched, newValue != lastCriteria else { return }
            lastCriteria = newValue
            let districtsChanged = newValue.districts != lastDistricts
            lastDistricts = newValue.districts
            Task { await reload(criteria: newValue, recenter: districtsChanged) }
        }
        .onChange(of: isVisible) { _, visible in
            // 從列表切回地圖時，只有在條件變過才重查；單純切換保留原本的
            // 鏡頭與標記，不會閃一下重新載入。
            guard visible, hasSearched, criteria != lastCriteria else { return }
            lastCriteria = criteria
            let districtsChanged = criteria.districts != lastDistricts
            lastDistricts = criteria.districts
            Task { await reload(criteria: criteria, recenter: districtsChanged) }
        }
    }

    // MARK: - Camera

    /// 重查標記；`recenter` 為真且已選行政區時，先把鏡頭移到該行政區。
    private func reload(criteria: SearchCriteria, recenter: Bool) async {
        var target = region
        if recenter, !criteria.districts.isEmpty,
           let located = await model.locateRegion(for: criteria) {
            target = located
            apply(region: located)
        }
        await model.search(criteria: criteria, region: target)
    }

    private func apply(region newRegion: MKCoordinateRegion) {
        region = newRegion
        position = .region(newRegion)
        selected = nil
    }

    /// MapKit 會為了符合畫面比例微調程式指定的範圍，用容差比對才不會
    /// 每次定位都多打一次 API。
    private func isSameRegion(_ lhs: MKCoordinateRegion, _ rhs: MKCoordinateRegion) -> Bool {
        let spanTolerance = max(0.0005, rhs.span.latitudeDelta * 0.05)
        let spanToleranceLng = max(0.0005, rhs.span.longitudeDelta * 0.05)
        return abs(lhs.center.latitude - rhs.center.latitude) < 0.0005
            && abs(lhs.center.longitude - rhs.center.longitude) < 0.0005
            && abs(lhs.span.latitudeDelta - rhs.span.latitudeDelta) < spanTolerance
            && abs(lhs.span.longitudeDelta - rhs.span.longitudeDelta) < spanToleranceLng
    }

    // MARK: - Overlays

    @ViewBuilder
    private var overlays: some View {
        VStack(spacing: WOWSpacing.sm) {
            if model.truncated {
                Text("範圍內房源過多，僅顯示部分標記，請放大地圖")
                    .font(.caption)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 8)
                    .background(.thinMaterial, in: Capsule())
            }

            if let selected {
                selectionCard(selected)
            } else if model.hasLoaded && model.markers.isEmpty && !model.isLoading {
                Text("這個範圍沒有符合條件的房源")
                    .font(.footnote)
                    .padding(.horizontal, 14)
                    .padding(.vertical, 10)
                    .background(.thinMaterial, in: Capsule())
            }

            if model.isLoading {
                ProgressView()
                    .padding(10)
                    .background(.thinMaterial, in: Circle())
            }

            if let error = model.errorMessage, model.markers.isEmpty {
                Text(error)
                    .font(.caption)
                    .multilineTextAlignment(.center)
                    .padding(10)
                    .background(.thinMaterial, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            }
        }
        .padding(.horizontal, WOWSpacing.md)
        .padding(.bottom, WOWSpacing.md)
    }

    /// 依目前縮放把附近的標記併成一顆；放大後自然拆開。
    private var clusters: [MapCluster] {
        // 格線跟著可視範圍縮放。下限刻意留很小（約 13m），否則放到最大時
        // 固定的 0.0015°（約 165m）會讓叢集永遠拆不開，數字看起來像被寫死。
        let cell = max(region.span.latitudeDelta / 4, 0.00012)
        let cellLongitude = max(region.span.longitudeDelta / 4, 0.00012)

        var buckets: [String: [MapMarker]] = [:]
        for marker in model.markers {
            let latKey = Int(floor(marker.latitude / cell))
            let lonKey = Int(floor(marker.longitude / cellLongitude))
            buckets["\(latKey),\(lonKey)", default: []].append(marker)
        }

        return buckets.map { key, markers in
            let latitude = markers.map(\.latitude).reduce(0, +) / Double(markers.count)
            let longitude = markers.map(\.longitude).reduce(0, +) / Double(markers.count)
            return MapCluster(id: key, coordinate: CLLocationCoordinate2D(latitude: latitude, longitude: longitude), markers: markers)
        }
    }

    private func clusterPill(_ cluster: MapCluster) -> some View {
        let rents = cluster.markers.map(\.rent)
        let minimum = rents.min() ?? 0
        return VStack(spacing: 0) {
            Text("\(cluster.markers.count)")
                .font(.caption.weight(.bold))
            Text("$" + minimum.formatted())
                .font(.system(size: 9, weight: .semibold))
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 5)
        .background(WOWColor.forest, in: Capsule())
        .foregroundStyle(WOWColor.cream)
        .overlay(Capsule().stroke(.white.opacity(0.75), lineWidth: 1.5))
        .shadow(radius: 2, y: 1)
    }

    /// 多筆房源可能共用同一個地理編碼點（地址只到路段／巷弄），
    /// 這種叢集再放大也拆不開，改用清單呈現。
    private func canSplit(_ cluster: MapCluster) -> Bool {
        guard cluster.markers.count > 1 else { return false }
        let lats = cluster.markers.map(\.latitude)
        let lngs = cluster.markers.map(\.longitude)
        guard let minLat = lats.min(), let maxLat = lats.max(),
              let minLng = lngs.min(), let maxLng = lngs.max() else { return false }
        return max(maxLat - minLat, maxLng - minLng) > 0.00008
    }

    private func zoom(into cluster: MapCluster) {
        let span = MKCoordinateSpan(
            latitudeDelta: max(region.span.latitudeDelta / 3, 0.0005),
            longitudeDelta: max(region.span.longitudeDelta / 3, 0.0005)
        )
        withAnimation {
            position = .region(MKCoordinateRegion(center: cluster.coordinate, span: span))
        }
    }

    private func rentPill(_ marker: MapMarker) -> some View {
        let isSelected = selected?.id == marker.id
        return Text("$\(marker.rent.formatted())")
            .font(.caption2.weight(.bold))
            .padding(.horizontal, 8)
            .padding(.vertical, 4)
            .background(isSelected ? WOWColor.gold : WOWColor.forest, in: Capsule())
            .foregroundStyle(isSelected ? WOWColor.forest : WOWColor.cream)
            .overlay(Capsule().stroke(.white.opacity(0.7), lineWidth: 1))
            .shadow(radius: 2, y: 1)
    }

    private func selectionCard(_ marker: MapMarker) -> some View {
        NavigationLink(value: marker.id) {
            HStack(spacing: WOWSpacing.sm) {
                AsyncImage(url: marker.imageURL) { phase in
                    if case .success(let image) = phase {
                        image.resizable().scaledToFill()
                    } else {
                        WOWColor.gold.opacity(0.15)
                    }
                }
                .frame(width: 84, height: 64)
                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))

                VStack(alignment: .leading, spacing: 3) {
                    Text("NT$ \(marker.rent.formatted()) / 月")
                        .font(.subheadline.weight(.bold))
                        .foregroundStyle(WOWTheme.title)
                    Text("\(marker.district)・\(marker.rentalType ?? "—")")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    HStack(spacing: 6) {
                        if let area = marker.areaPing {
                            Text(String(format: "%.1f 坪", area))
                        }
                        if marker.approximate {
                            Text("位置為推估")
                        }
                    }
                    .font(.caption2)
                    .foregroundStyle(.secondary)
                }
                Spacer()
                Image(systemName: "chevron.right")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            .padding(WOWSpacing.sm)
            .background(WOWTheme.card, in: RoundedRectangle(cornerRadius: WOWRadius.card, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: WOWRadius.card, style: .continuous)
                    .stroke(WOWTheme.border, lineWidth: 1)
            )
        }
        .buttonStyle(.plain)
        .overlay(alignment: .topTrailing) {
            Button {
                selected = nil
            } label: {
                Image(systemName: "xmark.circle.fill")
                    .foregroundStyle(.secondary)
            }
            .buttonStyle(.plain)
            .padding(6)
        }
    }

    // MARK: - Search

    private func scheduleSearch() {
        searchTask?.cancel()
        let criteria = criteria
        let region = region
        searchTask = Task {
            try? await Task.sleep(for: .milliseconds(450))
            guard !Task.isCancelled else { return }
            await model.search(criteria: criteria, region: region)
        }
    }
}

extension MapMarker {
    var coordinate: CLLocationCoordinate2D {
        CLLocationCoordinate2D(latitude: latitude, longitude: longitude)
    }
}

struct MapCluster: Identifiable {
    let id: String
    let coordinate: CLLocationCoordinate2D
    let markers: [MapMarker]
}

/// 同一個地理編碼點上可能疊了幾十筆房源，列出清單讓使用者直接挑選。
private struct ClusterListingSheet: View {
    let cluster: MapCluster

    @Environment(\.dismiss) private var dismiss

    private var markers: [MapMarker] {
        cluster.markers.sorted { $0.rent < $1.rent }
    }

    var body: some View {
        NavigationStack {
            List(markers) { marker in
                NavigationLink(value: marker.id) {
                    row(marker)
                }
            }
            .navigationTitle("\(cluster.markers.count) 間房源")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("關閉") { dismiss() }
                }
            }
            .navigationDestination(for: Int.self) { ListingDetailView(listingID: $0) }
        }
    }

    private func row(_ marker: MapMarker) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            HStack(alignment: .firstTextBaseline, spacing: 2) {
                Text("NT$ \(marker.rent.formatted())")
                    .font(.subheadline.weight(.semibold))
                Text("/ 月")
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
            Text(meta(marker))
                .font(.caption)
                .foregroundStyle(.secondary)
            if marker.approximate {
                Text("位置為推估值")
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
        }
        .padding(.vertical, 2)
    }

    private func meta(_ marker: MapMarker) -> String {
        var parts = [marker.district, marker.rentalType ?? "—"]
        if let area = marker.areaPing {
            parts.append(String(format: "%.1f 坪", area))
        }
        return parts.joined(separator: "・")
    }
}
