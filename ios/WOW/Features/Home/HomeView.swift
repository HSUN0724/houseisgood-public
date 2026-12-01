import AppIntents
import SwiftUI

/// 搜尋頁的導覽參數；放在根層註冊，讓深層的卡片也能推入詳情。
struct SearchRoute: Hashable {
    var district: String?
    var keyword: String?
}

struct HomeView: View {
    @State private var model = HomeViewModel()
    @State private var selectedDistrict: String?
    @State private var showsDistrictPicker = false
    @State private var path = NavigationPath()

    @Environment(\.colorScheme) private var colorScheme

    init() {
        #if DEBUG
        let defaults = UserDefaults.standard
        if let district = defaults.string(forKey: "WOWHomeDistrict") {
            _selectedDistrict = State(initialValue: district)
        }
        if defaults.bool(forKey: "WOWShowDistrictPicker") {
            _showsDistrictPicker = State(initialValue: true)
        }
        #endif
    }

    var body: some View {
        NavigationStack(path: $path) {
            GeometryReader { proxy in
                ScrollView {
                    VStack(spacing: 0) {
                        hero(width: proxy.size.width)

                        // Siri 提示：教使用者「用 WOW 挖屋 找房」這個片語。
                        // 使用者關掉後系統會自己記住，不會一直出現。
                        SiriTipView(intent: SearchListingsIntent())
                            .padding(.horizontal, WOWSpacing.md)
                            .padding(.top, WOWSpacing.md)

                        VStack(alignment: .leading, spacing: WOWSpacing.lg) {
                            recommendedSection
                        }
                        .padding(.horizontal, WOWSpacing.md)
                        .padding(.top, WOWSpacing.lg)
                        .padding(.bottom, WOWSpacing.xl)
                    }
                }
            }
            .background(WOWTheme.background.ignoresSafeArea())
            .navigationTitle("WOW 挖屋")
            .navigationBarTitleDisplayMode(.inline)
            .navigationDestination(for: Int.self) { ListingDetailView(listingID: $0) }
            .navigationDestination(for: SearchRoute.self) { route in
                SearchView(initialDistrict: route.district, initialKeyword: route.keyword)
            }
            .refreshable { await model.load(force: true) }
            .task {
                await model.load()
                #if DEBUG
                if UserDefaults.standard.bool(forKey: "WOWHomeAutoSearch") {
                    startSearch()
                    if let raw = UserDefaults.standard.string(forKey: "WOWPushListing"),
                       let id = Int(raw) {
                        try? await Task.sleep(nanoseconds: 2_000_000_000)
                        path.append(id)
                    }
                }
                #endif
            }
            .sheet(isPresented: $showsDistrictPicker) {
                HomeDistrictPicker(
                    selection: $selectedDistrict,
                    availableDistricts: model.meta?.districts ?? []
                )
                .presentationDetents([.medium, .large])
                .presentationDragIndicator(.visible)
            }
        }
    }

    // MARK: - Hero

    private func hero(width: CGFloat) -> some View {
        let height = min(width * 1050 / 1170, 440)

        return ZStack(alignment: .top) {
            Image("HomeHero")
                .resizable()
                .scaledToFill()
                .frame(width: width, height: height)
                .clipped()

            VStack(spacing: WOWSpacing.md) {
                VStack(spacing: WOWSpacing.sm) {
                    Text("挖到適合你的家")
                        .font(.system(size: 32, weight: .black))
                        .foregroundStyle(WOWTheme.title)
                    Text("先告訴我們你想住哪裡，其他條件等等再慢慢選。")
                        .font(.subheadline)
                        .foregroundStyle(WOWTheme.title.opacity(0.75))
                        .multilineTextAlignment(.center)
                }

                searchBar
            }
            .padding(.horizontal, WOWSpacing.md)
            .padding(.top, 56)
            .frame(width: width)
        }
        .frame(width: width, height: height)
    }

    private var searchBar: some View {
        HStack(spacing: 6) {
            Button {
                showsDistrictPicker = true
            } label: {
                HStack(spacing: WOWSpacing.sm) {
                    Image(systemName: "mappin.and.ellipse")
                        .font(.subheadline)
                        .foregroundStyle(WOWTheme.accent)

                    Text(selectedDistrict ?? "你想住哪裡？")
                        .font(.subheadline.weight(.semibold))
                        .lineLimit(1)
                        .minimumScaleFactor(0.75)
                        .foregroundStyle(
                            selectedDistrict == nil
                                ? WOWTheme.title.opacity(0.45)
                                : WOWTheme.title
                        )

                    Spacer(minLength: 4)

                    Image(systemName: "chevron.down")
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(WOWTheme.title.opacity(0.6))
                }
                .padding(.leading, 12)
                .padding(.trailing, 8)
                .frame(maxWidth: .infinity, minHeight: 48)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(
                selectedDistrict.map { "已選擇 \($0)，點擊更換" } ?? "選擇行政區"
            )

            Button(action: startSearch) {
                HStack(spacing: 6) {
                    Image(systemName: "magnifyingglass")
                    Text("開始找房")
                }
                .font(.subheadline.weight(.bold))
                .foregroundStyle(WOWColor.cream)
                .padding(.horizontal, 16)
                .frame(height: 48)
                .background(
                    colorScheme == .dark ? WOWColor.forestSoft : WOWColor.forest,
                    in: RoundedRectangle(cornerRadius: 14, style: .continuous)
                )
            }
            .buttonStyle(.plain)
        }
        .padding(6)
        .background(
            WOWTheme.card,
            in: RoundedRectangle(cornerRadius: 24, style: .continuous)
        )
        .overlay(
            RoundedRectangle(cornerRadius: 24, style: .continuous)
                .stroke(WOWTheme.border, lineWidth: 1)
        )
        .shadow(color: .black.opacity(0.18), radius: 16, y: 10)
    }

    private func startSearch() {
        path.append(SearchRoute(district: selectedDistrict, keyword: nil))
    }

    // MARK: - 精選房源

    private var recommendedSection: some View {
        VStack(alignment: .leading, spacing: WOWSpacing.md) {
            HStack {
                Text("精選房源")
                    .font(.headline)
                    .foregroundStyle(WOWTheme.title)
                Spacer()
                if model.hasLoaded {
                    Text("\(model.cards.count) 筆")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }

            if model.isLoading && model.cards.isEmpty {
                LazyVGrid(columns: columns, spacing: WOWSpacing.md) {
                    ForEach(0..<4, id: \.self) { _ in
                        skeletonCard
                    }
                }
            } else if let error = model.errorMessage, model.cards.isEmpty {
                VStack(spacing: WOWSpacing.sm) {
                    Text(error)
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                    Button("重試") {
                        Task { await model.load(force: true) }
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(WOWColor.forest)
                }
                .frame(maxWidth: .infinity)
                .padding(WOWSpacing.md)
                .wowCard()
            } else {
                LazyVGrid(columns: columns, spacing: WOWSpacing.md) {
                    ForEach(model.cards) { card in
                        ListingCardView(card: card)
                    }
                }
            }
        }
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
    HomeView()
}
