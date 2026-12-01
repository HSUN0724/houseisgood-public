import SwiftUI

struct RootView: View {
    @State private var selectedTab = 0
    @State private var debugRoute: DebugRoute?
    @State private var router = DeepLinkRouter.shared
    @State private var presentation: DeepLinkPresentation?

    /// 只在 DEBUG 生效：讓自動驗證可以直接開到指定畫面。
    enum DebugRoute: Identifiable {
        case search(String?)
        case listing(Int)
        case register
        case forgotPassword
        case resetPassword
        case filters

        var id: String {
            switch self {
            case .search: return "search"
            case .listing(let id): return "listing-\(id)"
            case .register: return "register"
            case .forgotPassword: return "forgot"
            case .resetPassword: return "reset"
            case .filters: return "filters"
            }
        }
    }

    init() {
        #if DEBUG
        let defaults = UserDefaults.standard
        switch defaults.string(forKey: "WOWStartTab") {
        case "assistant": _selectedTab = State(initialValue: 1)
        case "favorites": _selectedTab = State(initialValue: 2)
        case "compare": _selectedTab = State(initialValue: 3)
        case "profile": _selectedTab = State(initialValue: 4)
        default: break
        }
        if let route = defaults.string(forKey: "WOWStartRoute") {
            switch route {
            case "search":
                _debugRoute = State(initialValue: .search(nil))
            case "register":
                _debugRoute = State(initialValue: .register)
            case "forgot":
                _debugRoute = State(initialValue: .forgotPassword)
            case "reset":
                _debugRoute = State(initialValue: .resetPassword)
            case "filters":
                _debugRoute = State(initialValue: .filters)
            default:
                if route.hasPrefix("listing:"), let id = Int(route.dropFirst("listing:".count)) {
                    _debugRoute = State(initialValue: .listing(id))
                } else if route.hasPrefix("search:") {
                    _debugRoute = State(initialValue: .search(String(route.dropFirst("search:".count))))
                }
            }
        }
        #endif
    }

    var body: some View {
        TabView(selection: $selectedTab) {
            HomeView()
                .tabItem { Label("找房", systemImage: "house.fill") }
                .tag(0)

            AssistantView()
                .tabItem { Label("WOW 貓", systemImage: "sparkles") }
                .tag(1)

            FavoritesView()
                .tabItem { Label("收藏", systemImage: "heart") }
                .tag(2)

            CompareView()
                .tabItem { Label("比較", systemImage: "square.split.2x1") }
                .tag(3)

            ProfileView()
                .tabItem { Label("我的", systemImage: "person.crop.circle") }
                .tag(4)
        }
        .tint(WOWTheme.accent)
        .onOpenURL { router.open($0) }
        .onChange(of: router.pending) { _, _ in
            handlePendingDeepLink()
        }
        .fullScreenCover(item: $presentation) { item in
            deepLinkPage(item.link)
        }
        .task {
            // App 冷啟動時 `onChange` 不會觸發，所以在 restore 之前先處理一次；
            // Siri／捷徑會在 App 開啟前就把 pending 放好。
            handlePendingDeepLink()
            await SessionStore.shared.restore()
            #if DEBUG
            // 驗收用：`-WOWOpenURL "wow://search?district=大安區"` 不必經過系統的開啟確認。
            if let raw = UserDefaults.standard.string(forKey: "WOWOpenURL"),
               let url = URL(string: raw) {
                router.open(url)
            }
            // 自動驗收用：`-WOWSeedFavorite <id>` 會透過真正的 PUT 端點加入收藏。
            if let value = UserDefaults.standard.string(forKey: "WOWSeedFavorite"),
               let id = Int(value) {
                try? await WOWService.shared.addFavorite(id: id)
                await FavoritesStore.shared.refresh()
            }
            #endif
        }
        .sheet(item: $debugRoute) { route in
            #if DEBUG
            NavigationStack {
                switch route {
                case .search(let keyword):
                    SearchView(initialKeyword: keyword)
                        .navigationDestination(for: Int.self) { ListingDetailView(listingID: $0) }
                case .listing(let id):
                    ListingDetailView(listingID: id)
                case .register:
                    RegisterView()
                case .forgotPassword:
                    ForgotPasswordView()
                case .resetPassword:
                    ResetPasswordView()
                case .filters:
                    DebugFilterHost()
                }
            }
            #endif
        }
    }

    // MARK: - Deep link

    /// 切 tab 或開頁面；一筆只處理一次。
    private func handlePendingDeepLink() {
        guard let link = router.consume() else { return }
        switch link {
        case .search, .listing:
            presentation = DeepLinkPresentation(link: link)
        case .favorites:
            selectedTab = 2
        case .compare:
            selectedTab = 3
        case .assistant:
            selectedTab = 1
        }
    }

    @ViewBuilder
    private func deepLinkPage(_ link: DeepLink) -> some View {
        NavigationStack {
            Group {
                switch link {
                case .search(let criteria):
                    SearchView(initialCriteria: criteria)
                case .listing(let id):
                    ListingDetailView(listingID: id)
                default:
                    EmptyView()
                }
            }
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button("關閉") { presentation = nil }
                }
            }
        }
    }
}

/// `fullScreenCover(item:)` 需要 `Identifiable`；`SearchCriteria` 不是 `Hashable`，
/// 所以每次用新的 UUID 當識別碼，同一個連結連按兩次也會重新開啟。
private struct DeepLinkPresentation: Identifiable {
    let id = UUID()
    let link: DeepLink
}

#if DEBUG
/// 只為自動驗收存在的篩選頁宿主：先載入 meta 再顯示 FilterSheet。
private struct DebugFilterHost: View {
    @State private var meta: Meta?

    var body: some View {
        FilterSheet(criteria: SearchCriteria(), meta: meta) { _ in }
            .task { meta = try? await WOWService.shared.meta() }
    }
}
#endif

#Preview {
    RootView()
}
