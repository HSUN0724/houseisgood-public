import SwiftUI

struct ProfileView: View {
    @State private var session = SessionStore.shared
    @State private var showsLogin = false
    @State private var showsDiagnostics = false

    var body: some View {
        NavigationStack {
            List {
                Section {
                    if let user = session.user {
                        VStack(alignment: .leading, spacing: WOWSpacing.xs) {
                            Text(user.displayName)
                                .font(.headline)
                            Text(user.email)
                                .font(.footnote)
                                .foregroundStyle(.secondary)
                            if user.isLandlord == true {
                                Text("房東帳號")
                                    .font(.caption2.weight(.semibold))
                                    .padding(.horizontal, 8)
                                    .padding(.vertical, 3)
                                    .background(WOWColor.gold.opacity(0.35), in: Capsule())
                            }
                        }
                        .padding(.vertical, 4)
                    } else {
                        VStack(alignment: .leading, spacing: WOWSpacing.sm) {
                            Text("尚未登入")
                                .font(.headline)
                            Text("登入後可以收藏房源、跨裝置同步。")
                                .font(.footnote)
                                .foregroundStyle(.secondary)
                            Button("登入 / 註冊") { showsLogin = true }
                                .buttonStyle(.borderedProminent)
                                .tint(WOWColor.forest)
                        }
                        .padding(.vertical, 4)
                    }
                }

                Section("Sprint 0 驗證") {
                    Button("連線與登入診斷") { showsDiagnostics = true }
                    if session.user != nil {
                        Button("登出", role: .destructive) {
                            Task { await session.logout() }
                        }
                    }
                }

                Section("關於") {
                    LabeledContent("版本", value: appVersion)
                    LabeledContent("API", value: "wow.idv.tw")
                }
            }
            .navigationTitle("我的")
            .task {
                if session.user == nil {
                    await session.restore()
                }
            }
            .sheet(isPresented: $showsLogin) {
                LoginView()
            }
            .sheet(isPresented: $showsDiagnostics) {
                DiagnosticsView()
            }
        }
    }

    private var appVersion: String {
        let version = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "?"
        let build = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "?"
        return "\(version) (\(build))"
    }
}

#Preview {
    ProfileView()
}
