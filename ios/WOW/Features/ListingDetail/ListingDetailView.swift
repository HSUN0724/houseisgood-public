import SwiftUI
import MapKit

struct ListingDetailView: View {
    let listingID: Int

    @State private var model = ListingDetailViewModel()
    @State private var session = SessionStore.shared
    @State private var favorites = FavoritesStore.shared
    @State private var compare = CompareStore.shared
    @State private var showsLogin = false
    @State private var isToggling = false

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView {
                if let detail = model.detail {
                    content(detail)
                } else if model.isLoading {
                    ProgressView()
                        .padding(.top, 120)
                } else {
                    VStack(spacing: WOWSpacing.sm) {
                        Text(model.errorMessage ?? "載入失敗")
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                        Button("重試") {
                            Task { await model.load(id: listingID, force: true) }
                        }
                        .buttonStyle(.borderedProminent)
                        .tint(WOWColor.forest)
                    }
                    .padding(.top, 120)
                }
            }
            .background(WOWTheme.background.ignoresSafeArea())
            .navigationTitle("房源詳情")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    compareToolbarButton
                }
                ToolbarItem(placement: .topBarTrailing) {
                    favoriteToolbarButton
                }
            }
            .sheet(isPresented: $showsLogin) {
                LoginView()
            }
            .task {
                await model.load(id: listingID)
                if session.isLoggedIn && !favorites.isLoaded {
                    await favorites.refresh()
                }
                #if DEBUG
                if UserDefaults.standard.bool(forKey: "WOWScrollToLocation") {
                    try? await Task.sleep(nanoseconds: 1_500_000_000)
                    withAnimation {
                        proxy.scrollTo("location", anchor: .top)
                    }
                }
                #endif
            }
        }
    }

    // MARK: - Content

    @ViewBuilder
    private func content(_ detail: ListingDetail) -> some View {
        VStack(alignment: .leading, spacing: WOWSpacing.lg) {
            gallery(detail)
            header(detail)
            facts(detail)
            if let radar = detail.radar, !radar.axes.isEmpty {
                radarSection(radar)
            }
            if detail.mrtStation != nil || detail.busStop != nil {
                traffic(detail)
            }
            fees(detail)
            equipment(detail)
            if let description = detail.description, !description.isEmpty {
                descriptionSection(description)
            }
            location(detail)
            source(detail)
        }
        .padding(.horizontal, WOWSpacing.md)
        .padding(.bottom, WOWSpacing.xl)
    }

    @ViewBuilder
    private func gallery(_ detail: ListingDetail) -> some View {
        let urls = detail.imageURLs
        if urls.isEmpty {
            RoundedRectangle(cornerRadius: WOWRadius.card, style: .continuous)
                .fill(WOWColor.gold.opacity(0.15))
                .frame(height: 220)
                .overlay {
                    Image(systemName: "house")
                        .font(.largeTitle)
                        .foregroundStyle(WOWTheme.accent.opacity(0.4))
                }
                .padding(.top, WOWSpacing.sm)
        } else {
            TabView {
                ForEach(Array(urls.enumerated()), id: \.offset) { _, url in
                    AsyncImage(url: url) { phase in
                        switch phase {
                        case .success(let image):
                            image.resizable().scaledToFill()
                        case .failure:
                            ZStack {
                                WOWColor.gold.opacity(0.12)
                                Image(systemName: "photo")
                                    .font(.largeTitle)
                                    .foregroundStyle(WOWTheme.accent.opacity(0.4))
                            }
                        default:
                            ZStack {
                                WOWColor.gold.opacity(0.12)
                                ProgressView()
                            }
                        }
                    }
                    .clipped()
                }
            }
            .tabViewStyle(.page(indexDisplayMode: .automatic))
            .frame(height: 260)
            .clipShape(RoundedRectangle(cornerRadius: WOWRadius.card, style: .continuous))
            .padding(.top, WOWSpacing.sm)
        }
    }

    private func header(_ detail: ListingDetail) -> some View {
        VStack(alignment: .leading, spacing: WOWSpacing.xs) {
            HStack(alignment: .firstTextBaseline, spacing: 4) {
                Text("NT$ \(detail.rent.formatted())")
                    .font(.system(size: 28, weight: .black))
                    .foregroundStyle(WOWTheme.title)
                Text("/ 月")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            Text(detail.title ?? "（無標題）")
                .font(.title3.weight(.semibold))
            HStack(spacing: 6) {
                Text(detail.district)
                Text("・")
                Text(detail.rentalType ?? "—")
                if let renovation = detail.renovation {
                    Text("・")
                    Text(renovation.label)
                }
            }
            .font(.footnote)
            .foregroundStyle(.secondary)
        }
    }

    private func facts(_ detail: ListingDetail) -> some View {
        let items: [(String, String)] = [
            ("格局", detail.layoutText.isEmpty ? "—" : detail.layoutText),
            ("坪數", detail.areaText ?? "—"),
            ("樓層", floorText(detail)),
            ("型態", detail.rentalType ?? "—"),
        ]
        return LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: WOWSpacing.sm), count: 2), spacing: WOWSpacing.sm) {
            ForEach(items, id: \.0) { label, value in
                VStack(alignment: .leading, spacing: 2) {
                    Text(label)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    Text(value)
                        .font(.subheadline.weight(.medium))
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(WOWSpacing.sm)
                .wowCard()
            }
        }
    }

    private func radarSection(_ radar: RadarData) -> some View {
        section("綜合評分") {
            VStack(alignment: .leading, spacing: WOWSpacing.sm) {
                RadarChart(
                    labels: radar.axes.map(\.label),
                    series: [
                        RadarSeries(
                            name: "本房源",
                            color: WOWColor.forest,
                            values: radar.axes.map(\.score)
                        )
                    ]
                )

                Text("同類樣本：\(radar.cohort.label)（\(radar.cohort.sampleSize ?? 0) 筆\(radar.cohort.fallback == true ? "，樣本較少" : "")）")
                    .font(.caption2)
                    .foregroundStyle(.secondary)

                ForEach(radar.axes) { axis in
                    HStack {
                        Text(axis.label)
                            .font(.caption)
                        Spacer()
                        Text(axisValueText(axis))
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }
            }
        }
    }

    private func axisValueText(_ axis: RadarAxis) -> String {
        guard let value = axis.value else { return "無資料" }
        switch axis.key {
        case "rent":
            return "\(Int(value.rounded()).formatted()) 元"
        case "area":
            return String(format: "%.1f 坪", value)
        default:
            return String(format: "%.1f", value)
        }
    }

    private func traffic(_ detail: ListingDetail) -> some View {
        section("交通") {
            VStack(alignment: .leading, spacing: WOWSpacing.sm) {
                if let mrt = detail.mrtStation, let name = mrt.name {
                    row(icon: "tram.fill", title: name, detail: mrt.distanceM.map { "\($0) m" } ?? "距離未知")
                }
                if let bus = detail.busStop, let name = bus.name {
                    row(icon: "bus.fill", title: name, detail: bus.distanceM.map { "\($0) m" } ?? "距離未知")
                }
            }
        }
    }

    private func fees(_ detail: ListingDetail) -> some View {
        let rows: [(String, String?)] = [
            ("押金", detail.deposit),
            ("租期", detail.rentalPeriod),
            ("租金包含", detail.rentIncludes),
            ("管理費", detail.managementFee),
            ("水費", detail.waterFee),
            ("電費", detail.electricityFee),
            ("車位費", detail.parkingFee),
            ("服務費", detail.serviceFee),
        ]
        let visible = rows.compactMap { label, value in value.map { (label, $0) } }
        return Group {
            if !visible.isEmpty {
                section("費用") {
                    VStack(alignment: .leading, spacing: 6) {
                        ForEach(visible, id: \.0) { label, value in
                            HStack(alignment: .top) {
                                Text(label)
                                    .font(.footnote)
                                    .foregroundStyle(.secondary)
                                    .frame(width: 68, alignment: .leading)
                                Text(value)
                                    .font(.footnote)
                            }
                        }
                    }
                }
            }
        }
    }

    private func equipment(_ detail: ListingDetail) -> some View {
        var labels: [String] = detail.amenities
        if let present = detail.furniturePresent {
            let furnitureLabels = present.filter { $0.value }.keys.map { model.furnitureLabel($0) }
            labels.append(contentsOf: furnitureLabels.sorted())
        }
        return Group {
            if !labels.isEmpty {
                section("設備") {
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 68), spacing: 6)], alignment: .leading, spacing: 6) {
                        ForEach(Array(Set(labels)).sorted(), id: \.self) { label in
                            Text(label)
                                .font(.caption)
                                .padding(.horizontal, 10)
                                .padding(.vertical, 6)
                                .background(WOWTheme.card, in: Capsule())
                                .overlay(Capsule().stroke(WOWTheme.border, lineWidth: 1))
                        }
                    }
                }
            }
        }
    }

    private func descriptionSection(_ text: String) -> some View {
        section("房屋說明") {
            Text(text)
                .font(.footnote)
                .lineSpacing(4)
        }
    }

    private func location(_ detail: ListingDetail) -> some View {
        Group {
            if let address = detail.fullAddress, !address.isEmpty {
                section("位置") {
                    VStack(alignment: .leading, spacing: WOWSpacing.sm) {
                        Text(address)
                            .font(.footnote)
                        if detail.approximate == true {
                            Text("位置為推估值（僅到路段或巷弄）")
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                        }
                        if let latitude = detail.latitude, let longitude = detail.longitude {
                            locationMap(
                                latitude: latitude,
                                longitude: longitude,
                                approximate: detail.approximate == true
                            )
                            Link(destination: mapsURL(latitude: latitude, longitude: longitude, name: detail.title ?? address)) {
                                Label("在 Apple 地圖開啟", systemImage: "map")
                                    .font(.footnote.weight(.medium))
                            }
                        }
                    }
                }
            }
        }
        .id("location")
    }

    private func locationMap(latitude: Double, longitude: Double, approximate: Bool) -> some View {
        let coordinate = CLLocationCoordinate2D(latitude: latitude, longitude: longitude)
        let meters: CLLocationDistance = approximate ? 900 : 500
        let region = MKCoordinateRegion(
            center: coordinate,
            latitudinalMeters: meters,
            longitudinalMeters: meters
        )

        return Map(initialPosition: .region(region), interactionModes: [.pan, .zoom]) {
            Marker("房源位置", coordinate: coordinate)
                .tint(WOWColor.forest)
            if approximate {
                MapCircle(center: coordinate, radius: 250)
                    .foregroundStyle(WOWColor.gold.opacity(0.18))
                    .stroke(WOWColor.gold.opacity(0.55), lineWidth: 1)
            }
        }
        .mapStyle(.standard(elevation: .flat))
        .frame(height: 200)
        .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 14, style: .continuous)
                .stroke(WOWTheme.border, lineWidth: 1)
        )
        .accessibilityLabel("房源位置地圖")
    }

    private func source(_ detail: ListingDetail) -> some View {
        Group {
            if let sourceURL = detail.sourceUrl.flatMap(URL.init(string:)) {
                section("資料來源") {
                    Link(destination: sourceURL) {
                        Label("查看原始刊登", systemImage: "link")
                            .font(.footnote.weight(.medium))
                    }
                }
            }
        }
    }

    // MARK: - Pieces

    private func section<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: WOWSpacing.sm) {
            Text(title)
                .font(.headline)
                .foregroundStyle(WOWTheme.title)
            content()
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(WOWSpacing.md)
                .wowCard()
        }
    }

    private func row(icon: String, title: String, detail: String) -> some View {
        HStack(spacing: WOWSpacing.sm) {
            Image(systemName: icon)
                .foregroundStyle(WOWTheme.accent)
            Text(title)
                .font(.footnote.weight(.medium))
            Spacer()
            Text(detail)
                .font(.caption)
                .foregroundStyle(.secondary)
        }
    }

    private func floorText(_ detail: ListingDetail) -> String {
        guard let floor = detail.floor else { return "—" }
        guard let total = detail.totalFloor else { return "\(floor) 樓" }
        return "\(floor) / \(total) 樓"
    }

    private func mapsURL(latitude: Double, longitude: Double, name: String) -> URL {
        var components = URLComponents(string: "https://maps.apple.com/")!
        components.queryItems = [
            URLQueryItem(name: "ll", value: "\(latitude),\(longitude)"),
            URLQueryItem(name: "q", value: name),
        ]
        return components.url ?? URL(string: "https://maps.apple.com/")!
    }

    private var compareToolbarButton: some View {
        Button {
            compare.toggle(listingID)
        } label: {
            Image(systemName: compare.contains(listingID) ? "square.split.2x1.fill" : "square.split.2x1")
                .foregroundStyle(compare.contains(listingID) ? WOWColor.gold : WOWTheme.title)
        }
        .accessibilityLabel(compare.contains(listingID) ? "移出比較" : "加入比較")
    }

    private var favoriteToolbarButton: some View {
        Button {
            guard let detail = model.detail else { return }
            if !session.isLoggedIn {
                showsLogin = true
                return
            }
            guard !isToggling else { return }
            isToggling = true
            Task {
                defer { isToggling = false }
                let card = favoriteCard(from: detail)
                do {
                    try await favorites.toggle(card)
                } catch let error as APIError where error.isUnauthorized {
                    showsLogin = true
                } catch {
                    // 靜默失敗；列表仍可操作。
                }
            }
        } label: {
            Image(systemName: favorites.isFavorite(listingID) ? "heart.fill" : "heart")
                .foregroundStyle(favorites.isFavorite(listingID) ? WOWColor.gold : WOWTheme.title)
        }
        .accessibilityLabel(favorites.isFavorite(listingID) ? "取消收藏" : "加入收藏")
    }

    /// 收藏 API 只回 id，但本機清單需要卡片資料，先用詳情資料組一張。
    private func favoriteCard(from detail: ListingDetail) -> ListingCard {
        ListingCard(
            id: detail.id,
            title: detail.title,
            rent: detail.rent,
            kind: detail.kind,
            rentalType: detail.rentalType ?? "",
            district: detail.district,
            areaPing: detail.areaPing,
            bedrooms: detail.bedrooms,
            livingRooms: detail.livingRooms,
            bathrooms: detail.bathrooms,
            floor: detail.floor,
            totalFloor: detail.totalFloor,
            mrtDistanceM: detail.mrtDistanceM,
            busDistanceM: detail.busDistanceM,
            imageUrl: detail.imageUrl,
            imageCount: detail.imageCount,
            sourceUrl: detail.sourceUrl,
            furniture: detail.furniture,
            amenities: detail.amenities,
            preferredHits: 0,
            preferredTotal: 0,
            preferredMatched: [],
            inferred: detail.inferred ?? false,
            renovation: detail.renovation,
            nearPlaceName: nil,
            nearPlaceDistanceM: nil,
            nearPlaceApproximate: nil,
            delisted: detail.delisted,
            updatedAt: nil,
            analysisStatus: nil,
            rank: nil
        )
    }
}

#Preview {
    NavigationStack {
        ListingDetailView(listingID: 31820)
    }
}
