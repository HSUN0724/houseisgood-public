import SwiftUI

struct SearchView: View {
    private enum ViewMode: String, CaseIterable {
        case list = "列表"
        case map = "地圖"
    }

    @State private var model: SearchViewModel
    @State private var showsFilters = false
    @State private var showsPreferences = false
    @State private var viewMode: ViewMode = .list
    /// 第一次切到地圖後才建立地圖；之後切回列表仍保留實例與鏡頭。
    @State private var hasShownMap = false

    init(
        initialDistrict: String? = nil,
        initialKeyword: String? = nil,
        initialCriteria: SearchCriteria? = nil
    ) {
        #if DEBUG
        // 驗收用：`-WOWSearchDistricts 中山區,大安區` 一次帶入多個行政區。
        let debugDistricts = (UserDefaults.standard.string(forKey: "WOWSearchDistricts") ?? "")
            .split(separator: ",")
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .filter { !$0.isEmpty }
        #else
        let debugDistricts: [String] = []
        #endif
        _model = State(initialValue: SearchViewModel(
            initialDistrict: initialDistrict,
            initialKeyword: initialKeyword,
            districts: debugDistricts,
            initialCriteria: initialCriteria
        ))
        #if DEBUG
        if UserDefaults.standard.string(forKey: "WOWSearchViewMode") == "map" {
            _viewMode = State(initialValue: .map)
            _hasShownMap = State(initialValue: true)
        }
        #endif
    }

    var body: some View {
        VStack(spacing: 0) {
            header
            ZStack {
                // 列表與地圖都留在畫面階層，只切換可見性；否則每次切換
                // 都會重建地圖、重打一次 `/api/search/map` 並把鏡頭拉回預設。
                listContent
                    .opacity(viewMode == .list ? 1 : 0)
                    .allowsHitTesting(viewMode == .list)
                    .accessibilityHidden(viewMode != .list)

                if hasShownMap {
                    MapSearchView(criteria: model.criteria, isVisible: viewMode == .map)
                        .opacity(viewMode == .map ? 1 : 0)
                        .allowsHitTesting(viewMode == .map)
                        .accessibilityHidden(viewMode != .map)
                }
            }
        }
        .onChange(of: viewMode) { _, mode in
            if mode == .map {
                hasShownMap = true
            }
        }
        .background(WOWTheme.background.ignoresSafeArea())
        .navigationTitle(navigationTitle)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                sortMenu
            }
            ToolbarItem(placement: .topBarTrailing) {
                preferencesButton
            }
            ToolbarItem(placement: .topBarTrailing) {
                filterButton
            }
        }
        .sheet(isPresented: $showsFilters) {
            FilterSheet(criteria: model.criteria, meta: model.meta) { criteria in
                Task { await model.apply(criteria) }
            }
        }
        .sheet(isPresented: $showsPreferences) {
            PreferencesSheet(preferences: model.preferences) { preferences in
                Task { await model.updatePreferences(preferences) }
            }
        }
        .task {
            await model.loadMeta()
            await model.search()
        }
    }

    // MARK: - Header

    private var header: some View {
        VStack(spacing: WOWSpacing.sm) {
            Picker("顯示方式", selection: $viewMode) {
                ForEach(ViewMode.allCases, id: \.self) { mode in
                    Text(mode.rawValue).tag(mode)
                }
            }
            .pickerStyle(.segmented)
            .padding(.horizontal, WOWSpacing.md)
        }
        .padding(.top, WOWSpacing.sm)
        .padding(.bottom, WOWSpacing.sm)
    }

    // MARK: - List

    private var listContent: some View {
        ScrollView {
            VStack(spacing: WOWSpacing.md) {
                summary
                results
                footer
            }
            .padding(.horizontal, WOWSpacing.md)
            .padding(.bottom, WOWSpacing.xl)
        }
    }

    private var summary: some View {
        HStack {
            if model.hasLoaded {
                Text(model.isRanking ? "共 \(model.total.formatted()) 筆・個人化排名" : "共 \(model.total.formatted()) 筆")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            } else if model.isLoading {
                Text("搜尋中…")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
            Spacer()
        }
    }

    private var results: some View {
        Group {
            if model.isLoading && model.items.isEmpty {
                LazyVGrid(columns: columns, spacing: WOWSpacing.md) {
                    ForEach(0..<6, id: \.self) { _ in
                        skeletonCard
                    }
                }
            } else if let error = model.errorMessage, model.items.isEmpty {
                VStack(spacing: WOWSpacing.sm) {
                    Text(error)
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                    Button("重試") {
                        Task { await model.search() }
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(WOWColor.forest)
                }
                .frame(maxWidth: .infinity)
                .padding(WOWSpacing.lg)
                .wowCard()
            } else if model.items.isEmpty && model.hasLoaded {
                VStack(spacing: WOWSpacing.sm) {
                    Image(systemName: "magnifyingglass")
                        .font(.title2)
                        .foregroundStyle(WOWTheme.accent)
                    Text("找不到符合條件的房源")
                        .font(.subheadline.weight(.medium))
                    Text("試著放寬租金或減少必要設備")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                    if model.appliedCount > 0 {
                        Button("清除條件") {
                            Task { await model.clearFilters() }
                        }
                        .buttonStyle(.borderedProminent)
                        .tint(WOWColor.forest)
                    }
                }
                .frame(maxWidth: .infinity)
                .padding(WOWSpacing.lg)
                .wowCard()
            } else {
                LazyVGrid(columns: columns, spacing: WOWSpacing.md) {
                    ForEach(model.items) { card in
                        ListingCardView(card: card)
                            .onAppear {
                                if card.id == model.items.last?.id {
                                    Task { await model.loadMore() }
                                }
                            }
                    }
                }
            }
        }
    }

    private var footer: some View {
        Group {
            if model.isLoadingMore {
                ProgressView()
                    .padding(.vertical, WOWSpacing.md)
            } else if model.hasLoaded && !model.items.isEmpty && !model.hasMore {
                Text("已顯示全部 \(model.total.formatted()) 筆")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .padding(.vertical, WOWSpacing.md)
            }
        }
    }

    // MARK: - Toolbar

    private var preferencesButton: some View {
        Button {
            showsPreferences = true
        } label: {
            HStack(spacing: 4) {
                Image(systemName: model.isRanking ? "star.fill" : "star")
                if model.isRanking {
                    Text("\(model.preferences.priorities.count)")
                        .font(.caption2.weight(.bold))
                        .padding(.horizontal, 5)
                        .padding(.vertical, 1)
                        .background(WOWColor.gold, in: Capsule())
                        .foregroundStyle(WOWColor.forest)
                }
            }
        }
        .accessibilityLabel("排名偏好")
    }

    private var filterButton: some View {
        Button {
            showsFilters = true
        } label: {
            HStack(spacing: 4) {
                Image(systemName: "line.3.horizontal.decrease.circle")
                if model.appliedCount > 0 {
                    Text("\(model.appliedCount)")
                        .font(.caption2.weight(.bold))
                        .padding(.horizontal, 5)
                        .padding(.vertical, 1)
                        .background(WOWColor.gold, in: Capsule())
                        .foregroundStyle(WOWColor.forest)
                }
            }
        }
        .accessibilityLabel("篩選")
    }

    private var sortMenu: some View {
        Menu {
            Button {
                Task {
                    model.criteria.sortBy = .relevance
                    await model.search()
                }
            } label: {
                Label("關聯性", systemImage: model.criteria.sortBy == .relevance ? "checkmark" : "")
            }
            Button {
                Task {
                    model.criteria.sortBy = .updatedAtDesc
                    await model.search()
                }
            } label: {
                Label("最新上架", systemImage: model.criteria.sortBy == .updatedAtDesc ? "checkmark" : "")
            }
        } label: {
            Image(systemName: "arrow.up.arrow.down")
        }
        .accessibilityLabel("排序")
    }

    // MARK: - Helpers

    private var navigationTitle: String {
        if let district = model.criteria.districts.first, model.criteria.districts.count == 1 {
            return district
        }
        return "搜尋房源"
    }

    private var columns: [GridItem] {
        [GridItem(.flexible(), spacing: WOWSpacing.md, alignment: .top), GridItem(.flexible(), spacing: WOWSpacing.md, alignment: .top)]
    }

    private var skeletonCard: some View {
        VStack(alignment: .leading, spacing: WOWSpacing.sm) {
            RoundedRectangle(cornerRadius: WOWRadius.button, style: .continuous)
                .fill(WOWColor.gold.opacity(0.18))
                .frame(height: 96)
            RoundedRectangle(cornerRadius: 4, style: .continuous)
                .fill(WOWTheme.skeleton)
                .frame(height: 12)
            RoundedRectangle(cornerRadius: 4, style: .continuous)
                .fill(WOWTheme.skeleton)
                .frame(width: 72, height: 12)
        }
        .padding(WOWSpacing.sm)
        .wowCard()
    }
}

#Preview {
    NavigationStack {
        SearchView(initialDistrict: "大安區")
            .navigationDestination(for: Int.self) { ListingDetailView(listingID: $0) }
    }
}
