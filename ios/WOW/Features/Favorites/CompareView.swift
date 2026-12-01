import SwiftUI

struct CompareView: View {
    private enum Mode: String, CaseIterable {
        case table = "表格"
        case personal = "個人化"
    }

    @State private var session = SessionStore.shared
    @State private var store = CompareStore.shared
    @State private var items: [ListingCard] = []
    @State private var isLoading = false
    @State private var errorMessage: String?
    @State private var showsLogin = false

    @State private var mode: Mode = .table
    @State private var personal: PersonalCompareResponse?
    @State private var personalLoading = false
    @State private var personalError: String?
    @State private var weights: [String: Double] = [
        "traffic": 1, "equipment": 1, "space": 1, "rent_burden": 1,
    ]

    init() {
        #if DEBUG
        if UserDefaults.standard.string(forKey: "WOWCompareMode") == "personal" {
            _mode = State(initialValue: .personal)
        }
        #endif
    }

    private let palette: [Color] = [
        WOWColor.forest,
        WOWColor.gold,
        Color(hex: 0x3B82F6),
        Color(hex: 0x8B5CF6),
    ]

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                if !store.ids.isEmpty && session.isLoggedIn {
                    Picker("模式", selection: $mode) {
                        ForEach(Mode.allCases, id: \.self) { mode in
                            Text(mode.rawValue).tag(mode)
                        }
                    }
                    .pickerStyle(.segmented)
                    .padding(.horizontal, WOWSpacing.md)
                    .padding(.vertical, WOWSpacing.sm)
                }

                content
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
            .background(WOWTheme.background.ignoresSafeArea())
            .navigationTitle("比較")
            .navigationBarTitleDisplayMode(.inline)
            .navigationDestination(for: Int.self) { ListingDetailView(listingID: $0) }
            .sheet(isPresented: $showsLogin) { LoginView() }
            .task(id: reloadKey) {
                guard session.isLoggedIn, !store.ids.isEmpty else { return }
                if mode == .table {
                    await load()
                } else {
                    await loadPersonal()
                }
            }
            .refreshable {
                await load()
                if mode == .personal { await loadPersonal() }
            }
            .toolbar {
                if !store.ids.isEmpty {
                    ToolbarItem(placement: .topBarTrailing) {
                        Button("清除", role: .destructive) {
                            store.clear()
                            items = []
                            personal = nil
                        }
                        .font(.footnote)
                    }
                }
            }
        }
    }

    @ViewBuilder
    private var content: some View {
        if store.ids.isEmpty {
            emptyState
        } else if !session.isLoggedIn {
            loginGate
        } else if mode == .table {
            tableContent
        } else {
            personalContent
        }
    }

    // MARK: - 基本表格

    @ViewBuilder
    private var tableContent: some View {
        if isLoading && items.isEmpty {
            ProgressView()
        } else if let errorMessage, items.isEmpty {
            errorState(errorMessage) { Task { await load() } }
        } else {
            ScrollView([.horizontal, .vertical]) {
                Grid(horizontalSpacing: 12, verticalSpacing: 10) {
                    GridRow(alignment: .top) {
                        Text("")
                            .frame(width: 64, alignment: .leading)
                        ForEach(items) { card in
                            header(card)
                        }
                    }
                    Divider().gridCellUnsizedAxes(.horizontal)

                    row("租金", items.map { "NT$ \($0.rent.formatted())" }, best: bestIndex(items.map { Double($0.rent) }, lowerIsBetter: true))
                    row("每坪", items.map { rentPerPing($0) }, best: bestIndex(items.map { perPingValue($0) }, lowerIsBetter: true))
                    row("行政區", items.map(\.district))
                    row("類型", items.map { $0.rentalType })
                    row("坪數", items.map { $0.areaPing.map { String(format: "%.1f 坪", $0) } ?? "—" }, best: bestIndex(items.map { $0.areaPing ?? 0 }, lowerIsBetter: false))
                    row("格局", items.map(\.layoutText))
                    row("樓層", items.map { floorText($0) })
                    row("捷運", items.map { $0.mrtDistanceM.map { "\($0) m" } ?? "—" }, best: bestIndex(items.map { Double($0.mrtDistanceM ?? .max) }, lowerIsBetter: true))
                    row("公車", items.map { $0.busDistanceM.map { "\($0) m" } ?? "—" })
                    row("設備", items.map { "\($0.amenities.count) 項" }, best: bestIndex(items.map { Double($0.amenities.count) }, lowerIsBetter: false))
                    row("裝潢", items.map { $0.renovation?.label ?? "—" })
                }
                .padding(WOWSpacing.md)
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            }
            .defaultScrollAnchor(.topLeading)
        }
    }

    // MARK: - 個人化比較

    @ViewBuilder
    private var personalContent: some View {
        if personalLoading && personal == nil {
            ProgressView()
        } else if let personalError, personal == nil {
            errorState(personalError) { Task { await loadPersonal() } }
        } else if let personal {
            ScrollView {
                VStack(alignment: .leading, spacing: WOWSpacing.lg) {
                    rentSummary(personal.rentSummary)
                    radarSection(personal)
                    scoreCards(personal)
                    if !personal.excludedDimensions.isEmpty {
                        excludedNote(personal.excludedDimensions)
                    }
                }
                .padding(WOWSpacing.md)
            }
            .refreshable { await loadPersonal() }
        } else {
            ProgressView()
        }
    }

    private func rentSummary(_ summary: RentSummary) -> some View {
        VStack(alignment: .leading, spacing: WOWSpacing.sm) {
            Text("租金摘要")
                .font(.headline)
                .foregroundStyle(WOWTheme.title)
            HStack(spacing: WOWSpacing.md) {
                summaryItem("最低", summary.min)
                summaryItem("中位數", summary.median)
                summaryItem("最高", summary.max)
            }
            if summary.mixedTypes {
                Text("這幾間房屋類型不同，租金僅供參考。")
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
        }
        .padding(WOWSpacing.md)
        .wowCard()
    }

    private func summaryItem(_ title: String, _ value: Int?) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title)
                .font(.caption)
                .foregroundStyle(.secondary)
            Text(value.map { "NT$ \($0.formatted())" } ?? "—")
                .font(.subheadline.weight(.semibold))
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func radarSection(_ response: PersonalCompareResponse) -> some View {
        let dimensions = response.commonDimensions.filter { CompareDimension.label[$0] != nil }

        return VStack(alignment: .leading, spacing: WOWSpacing.md) {
            Text("四維度比較")
                .font(.headline)
                .foregroundStyle(WOWTheme.title)

            RadarChart(
                labels: dimensions.map(CompareDimension.label),
                series: response.items.enumerated().map { index, item in
                    RadarSeries(
                        name: item.title ?? "房源 \(item.id)",
                        color: palette[index % palette.count],
                        values: dimensions.map { dimension in
                            item.score(for: dimension).map(Double.init)
                        }
                    )
                }
            )

            ForEach(dimensions, id: \.self) { dimension in
                HStack {
                    Text(CompareDimension.label(dimension))
                        .font(.caption)
                        .frame(width: 68, alignment: .leading)
                    Slider(
                        value: Binding(
                            get: { weights[dimension] ?? 1 },
                            set: { weights[dimension] = $0 }
                        ),
                        in: 0...2
                    )
                    .tint(WOWColor.forest)
                    Text(String(format: "%.1f", weights[dimension] ?? 1))
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                        .frame(width: 28, alignment: .trailing)
                }
            }
        }
        .padding(WOWSpacing.md)
        .wowCard()
    }

    private func scoreCards(_ response: PersonalCompareResponse) -> some View {
        let dimensions = response.commonDimensions.filter { CompareDimension.label[$0] != nil }
        let ranked = response.items.sorted { left, right in
            (weightedTotal(left, dimensions: dimensions) ?? -1) > (weightedTotal(right, dimensions: dimensions) ?? -1)
        }

        return VStack(alignment: .leading, spacing: WOWSpacing.md) {
            Text("加權總分")
                .font(.headline)
                .foregroundStyle(WOWTheme.title)

            ForEach(Array(ranked.enumerated()), id: \.element.id) { index, item in
                itemCard(
                    item,
                    dimensions: dimensions,
                    rank: index + 1,
                    color: palette[((response.items.firstIndex(where: { $0.id == item.id }) ?? 0) % palette.count)]
                )
            }
        }
    }

    private func itemCard(_ item: PersonalItem, dimensions: [String], rank: Int, color: Color) -> some View {
        VStack(alignment: .leading, spacing: WOWSpacing.sm) {
            HStack(spacing: WOWSpacing.sm) {
                NavigationLink(value: item.id) {
                    AsyncImage(url: item.imageURL) { phase in
                        if case .success(let image) = phase {
                            image.resizable().scaledToFill()
                        } else {
                            WOWColor.gold.opacity(0.15)
                        }
                    }
                    .frame(width: 76, height: 58)
                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                }
                .buttonStyle(.plain)

                VStack(alignment: .leading, spacing: 2) {
                    Text("#\(rank) \(item.title ?? "")")
                        .font(.subheadline.weight(.semibold))
                        .lineLimit(2)
                    Text("\(item.district)・\(item.rentalType ?? "—")・\(item.layoutText)")
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                }
                Spacer()
                if let total = weightedTotal(item, dimensions: dimensions) {
                    VStack(spacing: 0) {
                        Text(String(format: "%.0f", total))
                            .font(.title3.weight(.black))
                            .foregroundStyle(color)
                        Text("總分")
                            .font(.system(size: 9))
                            .foregroundStyle(.secondary)
                    }
                }
            }

            ForEach(dimensions, id: \.self) { dimension in
                if let score = item.score(for: dimension) {
                    HStack(spacing: WOWSpacing.sm) {
                        Text(CompareDimension.label(dimension))
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                            .frame(width: 56, alignment: .leading)
                        ProgressView(value: Double(score), total: 100)
                            .tint(color)
                        Text("\(score)")
                            .font(.caption2.weight(.semibold))
                            .frame(width: 26, alignment: .trailing)
                    }
                }
            }

            HStack(spacing: WOWSpacing.md) {
                if item.rentContext.perPing != nil {
                    Text("每坪 \(item.rentContext.perPing!.formatted()) 元")
                }
                if let percentile = item.rentContext.cohortPercentile {
                    Text("同類租金百分位 \(percentile)")
                }
            }
            .font(.caption2)
            .foregroundStyle(.secondary)

            if item.hard.status == "fail" || !item.confirm.isEmpty {
                Text(item.confirm.isEmpty ? "有需要確認的項目" : item.confirm.joined(separator: "、"))
                    .font(.caption2)
                    .foregroundStyle(.orange)
            }
        }
        .padding(WOWSpacing.md)
        .wowCard()
    }

    private func excludedNote(_ excluded: [ExcludedDimension]) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text("未納入比較")
                .font(.caption.weight(.semibold))
                .foregroundStyle(.secondary)
            ForEach(excluded) { dimension in
                Text("\(dimension.label)：\(dimension.reason)")
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(WOWSpacing.md)
        .wowCard()
    }

    // MARK: - 共用區塊

    private func header(_ card: ListingCard) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            ZStack(alignment: .topTrailing) {
                NavigationLink(value: card.id) {
                    AsyncImage(url: card.imageURL) { phase in
                        if case .success(let image) = phase {
                            image.resizable().scaledToFill()
                        } else {
                            WOWColor.gold.opacity(0.15)
                        }
                    }
                    .frame(width: 132, height: 96)
                    .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                }
                .buttonStyle(.plain)

                Button {
                    store.remove(card.id)
                    items.removeAll { $0.id == card.id }
                    personal = nil
                } label: {
                    Image(systemName: "xmark.circle.fill")
                        .foregroundStyle(.white, .black.opacity(0.45))
                }
                .buttonStyle(.plain)
                .padding(4)
            }

            Text(card.title ?? "")
                .font(.caption.weight(.medium))
                .lineLimit(2)
                .frame(width: 132, alignment: .leading)
        }
    }

    private func row(_ label: String, _ values: [String], best: Int? = nil) -> some View {
        GridRow {
            Text(label)
                .font(.caption)
                .foregroundStyle(.secondary)
                .frame(width: 64, alignment: .leading)

            ForEach(Array(values.enumerated()), id: \.offset) { index, value in
                Text(value)
                    .font(.caption)
                    .fontWeight(index == best ? .bold : .regular)
                    .padding(.horizontal, 6)
                    .padding(.vertical, 4)
                    .frame(width: 132, alignment: .leading)
                    .background(
                        index == best ? WOWColor.gold.opacity(0.25) : Color.clear,
                        in: RoundedRectangle(cornerRadius: 6, style: .continuous)
                    )
            }
        }
    }

    private var emptyState: some View {
        VStack(spacing: WOWSpacing.md) {
            Image(systemName: "square.split.2x1")
                .font(.system(size: 44, weight: .light))
                .foregroundStyle(WOWTheme.accent)
            Text("還沒有選擇比較的房源")
                .font(.headline)
            Text("在房源詳情點「加入比較」，最多可以選 4 間。")
                .font(.footnote)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
        }
        .padding(WOWSpacing.xl)
    }

    private var loginGate: some View {
        VStack(spacing: WOWSpacing.md) {
            Image(systemName: "person.crop.circle.badge.exclamationmark")
                .font(.system(size: 44, weight: .light))
                .foregroundStyle(WOWTheme.accent)
            Text("比較需要登入")
                .font(.headline)
            Text("登入後就能看到已選的 \(store.ids.count) 間房源比較。")
                .font(.footnote)
                .foregroundStyle(.secondary)
            Button("登入 / 註冊") { showsLogin = true }
                .buttonStyle(.borderedProminent)
                .tint(WOWColor.forest)
        }
        .padding(WOWSpacing.xl)
    }

    private func errorState(_ message: String, retry: @escaping () -> Void) -> some View {
        VStack(spacing: WOWSpacing.sm) {
            Text(message)
                .font(.footnote)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
            Button("重試", action: retry)
                .buttonStyle(.borderedProminent)
                .tint(WOWColor.forest)
        }
        .padding(WOWSpacing.lg)
    }

    private var reloadKey: String {
        let ids = store.ids.map(String.init).joined(separator: ",")
        return "\(mode.rawValue)-\(session.isLoggedIn)-\(ids)"
    }

    // MARK: - 載入與計算

    private func load() async {
        guard !store.ids.isEmpty, session.isLoggedIn else { return }
        isLoading = true
        errorMessage = nil
        defer { isLoading = false }

        do {
            items = try await WOWService.shared.compare(ids: store.ids)
            let returned = Set(items.map(\.id))
            for id in store.ids where !returned.contains(id) {
                store.remove(id)
            }
        } catch let error as APIError where error.isUnauthorized {
            showsLogin = true
        } catch {
            errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }
    }

    private func loadPersonal() async {
        guard !store.ids.isEmpty, session.isLoggedIn else { return }
        guard !personalLoading else { return }
        personalLoading = true
        personalError = nil
        defer { personalLoading = false }

        do {
            personal = try await WOWService.shared.personalCompare(ids: store.ids)
        } catch is CancellationError {
            // 切換分頁或重新載入造成的取消，不顯示錯誤。
        } catch let error as APIError where error.isUnauthorized {
            showsLogin = true
        } catch {
            #if DEBUG
            SpikeLog.write("personal compare failed: \(String(describing: error))")
            #endif
            personalError = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }
    }

    private func weightedTotal(_ item: PersonalItem, dimensions: [String]) -> Double? {
        let pairs = dimensions.compactMap { dimension -> (Double, Int)? in
            guard let score = item.score(for: dimension) else { return nil }
            return (weights[dimension] ?? 1, score)
        }
        let totalWeight = pairs.reduce(0) { $0 + $1.0 }
        guard totalWeight > 0 else { return nil }
        return pairs.reduce(0) { $0 + $1.0 * Double($1.1) } / totalWeight
    }

    private func perPingValue(_ card: ListingCard) -> Double {
        guard let area = card.areaPing, area > 0 else { return .greatestFiniteMagnitude }
        return Double(card.rent) / area
    }

    private func rentPerPing(_ card: ListingCard) -> String {
        guard let area = card.areaPing, area > 0 else { return "—" }
        return "\(Int((Double(card.rent) / area).rounded())) / 坪"
    }

    private func floorText(_ card: ListingCard) -> String {
        guard let floor = card.floor else { return "—" }
        guard let total = card.totalFloor else { return "\(floor) 樓" }
        return "\(floor) / \(total) 樓"
    }

    private func bestIndex(_ values: [Double], lowerIsBetter: Bool) -> Int? {
        guard values.count > 1 else { return nil }
        guard let best = lowerIsBetter ? values.min() : values.max() else { return nil }
        return values.firstIndex(of: best)
    }
}

#Preview {
    CompareView()
}
