import AppIntents

/// 5 組 Siri 片語，對應五個動作。
///
/// 片語裡的 `\(.applicationName)` 會換成「WOW 挖屋」，
/// 所以使用者可以說「用 WOW 挖屋 找大安區的房子」。
/// 帶參數的片語若沒講到參數，Siri 會接著問。
struct WOWShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(
            intent: SearchListingsIntent(),
            phrases: [
                "用 \(.applicationName) 找房",
                "用 \(.applicationName) 找 \(\.$district) 的房子"
            ],
            shortTitle: "找房",
            systemImageName: "magnifyingglass"
        )
        AppShortcut(
            intent: OpenListingIntent(),
            phrases: [
                "用 \(.applicationName) 打開 \(\.$listing)",
                "用 \(.applicationName) 看房源"
            ],
            shortTitle: "打開房源",
            systemImageName: "house"
        )
        AppShortcut(
            intent: ShowFavoritesIntent(),
            phrases: [
                "用 \(.applicationName) 看收藏",
                "用 \(.applicationName) 打開我的收藏"
            ],
            shortTitle: "看收藏",
            systemImageName: "heart"
        )
        AppShortcut(
            intent: AddToCompareIntent(),
            phrases: [
                "用 \(.applicationName) 把 \(\.$listing) 加入比較",
                "用 \(.applicationName) 加入比較"
            ],
            shortTitle: "加入比較",
            systemImageName: "square.split.2x1"
        )
        AppShortcut(
            intent: AskWowCatIntent(),
            phrases: [
                "問 \(.applicationName) 貓咪",
                "問 \(.applicationName) 租屋問題"
            ],
            shortTitle: "問 WOW 貓",
            systemImageName: "cat"
        )
    }
}
