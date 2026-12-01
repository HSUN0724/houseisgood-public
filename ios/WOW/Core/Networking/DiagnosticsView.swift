import SwiftUI

/// Sprint 0 的驗收工具：確認 TLS／Origin／Cookie 三個環節都正常。
struct DiagnosticsView: View {
    @Environment(\.dismiss) private var dismiss
    @State private var items: [Item] = []
    @State private var isRunning = false

    struct Item: Identifiable {
        enum Status { case pass, info, fail }
        let id = UUID()
        let text: String
        let status: Status
    }

    var body: some View {
        NavigationStack {
            List {
                Section("結果") {
                    if items.isEmpty {
                        HStack(spacing: WOWSpacing.sm) {
                            ProgressView()
                            Text(isRunning ? "檢查中…" : "尚未檢查")
                                .foregroundStyle(.secondary)
                        }
                    } else {
                        ForEach(items) { item in
                            HStack(alignment: .top, spacing: WOWSpacing.sm) {
                                Image(systemName: icon(for: item.status))
                                    .foregroundStyle(color(for: item.status))
                                Text(item.text)
                                    .font(.callout)
                                    .textSelection(.enabled)
                            }
                        }
                    }
                }

                Section {
                    Button("重新檢查") {
                        Task { await run() }
                    }
                    .disabled(isRunning)
                } footer: {
                    Text("登入狀態保存在系統的 wow_session cookie；App 重啟後這裡應顯示 200 與使用者名稱，即代表 session 有保存。")
                }
            }
            .navigationTitle("連線診斷")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("關閉") { dismiss() }
                }
            }
            .task { await run() }
        }
    }

    private func run() async {
        guard !isRunning else { return }
        isRunning = true
        items = []
        defer { isRunning = false }

        // 1. TLS + 一般 GET
        if let code = await APIClient.shared.status(path: "meta") {
            items.append(.init(text: "GET /api/meta → HTTP \(code)", status: code == 200 ? .pass : .fail))
        } else {
            items.append(.init(text: "GET /api/meta → 沒有回應（網路或 TLS 失敗）", status: .fail))
        }

        // 2. Cookie
        if let cookie = sessionCookie {
            let expiry: String
            if let date = cookie.expiresDate {
                expiry = date.formatted(date: .abbreviated, time: .shortened)
            } else {
                expiry = "session"
            }
            items.append(.init(text: "wow_session cookie 存在（到期：\(expiry)）", status: .pass))
        } else {
            items.append(.init(text: "wow_session cookie 不存在（尚未登入）", status: .info))
        }

        // 3. 會員身分
        do {
            let envelope: MeEnvelope = try await APIClient.shared.get("me")
            items.append(.init(text: "GET /api/me → 200（\(envelope.user.nickname), id=\(envelope.user.id)）", status: .pass))
        } catch let error as APIError {
            if error.isUnauthorized {
                items.append(.init(text: "GET /api/me → 401 尚未登入", status: .info))
            } else {
                let code = error.statusCode.map(String.init) ?? "-"
                items.append(.init(text: "GET /api/me → \(code) \(error.errorDescription ?? "")", status: .fail))
            }
        } catch {
            items.append(.init(text: "GET /api/me → \(error.localizedDescription)", status: .fail))
        }
    }

    private var sessionCookie: HTTPCookie? {
        HTTPCookieStorage.shared
            .cookies(for: APIClient.baseURL)?
            .first { $0.name == "wow_session" }
    }

    private func icon(for status: Item.Status) -> String {
        switch status {
        case .pass: return "checkmark.circle.fill"
        case .info: return "info.circle.fill"
        case .fail: return "xmark.octagon.fill"
        }
    }

    private func color(for status: Item.Status) -> Color {
        switch status {
        case .pass: return WOWColor.forestSoft
        case .info: return .secondary
        case .fail: return .red
        }
    }
}

#Preview {
    DiagnosticsView()
}
