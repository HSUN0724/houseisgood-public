import Foundation
import Observation

/// 全 App 共用的登入狀態。
///
/// Cookie 由系統保存，這裡只快取 `/api/me` 的結果；App 重啟後再打一次 `/api/me`
/// 就能知道 session 還在不在。
@MainActor
@Observable
final class SessionStore {
    static let shared = SessionStore()

    private(set) var user: SessionUser?
    private(set) var isRestoring = false
    private(set) var isSubmitting = false
    var lastError: String?

    var isLoggedIn: Bool { user != nil }

    private let client: APIClient

    init(client: APIClient = .shared) {
        self.client = client
    }

    /// App 啟動時呼叫；401 代表沒有有效 cookie，屬正常情況。
    func restore() async {
        guard !isRestoring else { return }
        isRestoring = true
        defer { isRestoring = false }

        do {
            let envelope: MeEnvelope = try await client.get("me")
            user = envelope.user
            await FavoritesStore.shared.refresh()
            #if DEBUG
            SpikeLog.write("restore OK id=\(envelope.user.id) nickname=\(envelope.user.nickname)")
            #endif
        } catch let error as APIError where error.isUnauthorized {
            user = nil
            #if DEBUG
            SpikeLog.write("restore 401 (no session cookie)")
            #endif
        } catch {
            // 網路錯誤不清掉既有狀態，讓使用者保有上次的登入資訊。
            lastError = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
            #if DEBUG
            SpikeLog.write("restore FAILED \(lastError ?? "")")
            #endif
        }
    }

    func login(email: String, password: String, rememberMe: Bool) async throws {
        guard !isSubmitting else { return }
        isSubmitting = true
        lastError = nil
        defer { isSubmitting = false }

        let payload = LoginPayload(
            email: email.trimmingCharacters(in: .whitespacesAndNewlines),
            password: password,
            rememberMe: rememberMe
        )
        do {
            let envelope: AuthEnvelope = try await client.post("login", body: payload)
            user = envelope.user
            await FavoritesStore.shared.refresh()
        } catch {
            lastError = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
            throw error
        }
    }

    func logout() async {
        // 後端會清 cookie；即使失敗也先把本機狀態清掉。
        try? await client.postIgnoringResponse("logout")
        clearLocalSession()
    }

    /// 後端已撤銷 session（例如重設密碼）時使用。
    func clearLocalSession() {
        user = nil
        FavoritesStore.shared.clear()
    }
}
