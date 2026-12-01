import SwiftUI

struct FavoritesView: View {
    @State private var session = SessionStore.shared
    @State private var favorites = FavoritesStore.shared
    @State private var showsLogin = false

    var body: some View {
        NavigationStack {
            Group {
                if !session.isLoggedIn {
                    loginGate
                } else if favorites.isLoading && !favorites.isLoaded {
                    ProgressView()
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                } else if favorites.items.isEmpty {
                    emptyState
                } else {
                    list
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(WOWTheme.background.ignoresSafeArea())
            .navigationTitle("收藏")
            .navigationDestination(for: Int.self) { ListingDetailView(listingID: $0) }
            .sheet(isPresented: $showsLogin) {
                LoginView()
            }
            .task {
                if session.isLoggedIn {
                    await favorites.refresh()
                }
            }
            .refreshable {
                if session.isLoggedIn {
                    await favorites.refresh()
                }
            }
        }
    }

    private var list: some View {
        ScrollView {
            LazyVGrid(
                columns: [GridItem(.flexible(), spacing: WOWSpacing.md, alignment: .top), GridItem(.flexible(), spacing: WOWSpacing.md, alignment: .top)],
                spacing: WOWSpacing.md
            ) {
                ForEach(favorites.items) { card in
                    ListingCardView(card: card)
                }
            }
            .padding(WOWSpacing.md)
        }
    }

    private var loginGate: some View {
        VStack(spacing: WOWSpacing.md) {
            Image(systemName: "heart")
                .font(.system(size: 44, weight: .light))
                .foregroundStyle(WOWTheme.accent)
            Text("登入後就能收藏房源")
                .font(.headline)
            Text("收藏會跟著帳號同步，換裝置也不會遺失。")
                .font(.footnote)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
            Button("登入 / 註冊") {
                showsLogin = true
            }
            .buttonStyle(.borderedProminent)
            .tint(WOWColor.forest)
        }
        .padding(WOWSpacing.xl)
    }

    private var emptyState: some View {
        VStack(spacing: WOWSpacing.md) {
            Image(systemName: "heart.slash")
                .font(.system(size: 44, weight: .light))
                .foregroundStyle(WOWTheme.accent)
            Text("還沒有收藏的房源")
                .font(.headline)
            Text("在搜尋結果點愛心，就會出現在這裡。")
                .font(.footnote)
                .foregroundStyle(.secondary)
            NavigationLink("去找房") {
                SearchView()
            }
            .buttonStyle(.borderedProminent)
            .tint(WOWColor.forest)
        }
        .padding(WOWSpacing.xl)
    }
}

#Preview {
    FavoritesView()
}
