import SwiftUI

@main
struct WOWApp: App {
    init() {
        #if DEBUG
        // 自動驗收用：`-WOWRankPreset elevator,mrt_500` 預先寫入排名偏好。
        if let preset = UserDefaults.standard.string(forKey: "WOWRankPreset") {
            var preferences = SearchPreferences()
            preferences.priorities = preset
                .split(separator: ",")
                .compactMap { key in
                    let key = String(key)
                    guard let option = PriorityCatalog.option(for: key) else { return nil }
                    return PriorityCondition(key: key, threshold: option.defaultThreshold)
                }
            PreferencesStore.save(preferences)
        }

        // 自動驗收用：`-WOWSeedCompare 31820,25019` 預先放入比較清單。
        if let preset = UserDefaults.standard.string(forKey: "WOWSeedCompare") {
            let ids = preset.split(separator: ",").compactMap { Int($0) }
            if let data = try? JSONEncoder().encode(ids) {
                UserDefaults.standard.set(data, forKey: "compare_ids")
            }
        }

        // Sprint 0 驗證用：`simctl launch ... -WOWTestEmail x -WOWTestPassword y`
        // 會自動登入並把結果印到 console。平常執行不會觸發。
        let defaults = UserDefaults.standard
        if let email = defaults.string(forKey: "WOWTestEmail"),
           let password = defaults.string(forKey: "WOWTestPassword") {
            Task { @MainActor in
                let store = SessionStore.shared
                do {
                    try await store.login(email: email, password: password, rememberMe: false)
                    SpikeLog.write("login OK id=\(store.user?.id ?? -1) nickname=\(store.user?.nickname ?? "-")")
                } catch {
                    SpikeLog.write("login FAILED \(error.localizedDescription)")
                }
            }
        }
        #endif
    }

    var body: some Scene {
        WindowGroup {
            RootView()
        }
    }
}
