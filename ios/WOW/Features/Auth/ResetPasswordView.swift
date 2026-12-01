import SwiftUI

/// 重設密碼：Email 連結目前指向網頁版，App 內可手動貼上連結中的 token。
struct ResetPasswordView: View {
    @State private var token = ""
    @State private var newPassword = ""
    @State private var confirmPassword = ""
    @State private var isBusy = false
    @State private var errorMessage: String?
    @State private var successMessage: String?
    @State private var session = SessionStore.shared
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: WOWSpacing.md) {
                Text("設定新密碼")
                    .font(.title3.weight(.bold))
                    .foregroundStyle(WOWTheme.title)
                Text("代碼在重設連結的 `token=` 後面。")
                    .font(.footnote)
                    .foregroundStyle(.secondary)

                TextField("重設代碼", text: $token)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .padding(14)
                    .wowCard()

                SecureField("新密碼（至少 8 碼，含英文字母與數字）", text: $newPassword)
                    .textContentType(.newPassword)
                    .padding(14)
                    .wowCard()

                SecureField("確認新密碼", text: $confirmPassword)
                    .textContentType(.newPassword)
                    .padding(14)
                    .wowCard()

                Button {
                    Task { await submit() }
                } label: {
                    HStack {
                        Spacer()
                        if isBusy { ProgressView().tint(WOWColor.cream) }
                        Text(isBusy ? "更新中…" : "更新密碼")
                            .fontWeight(.semibold)
                        Spacer()
                    }
                    .padding(.vertical, 14)
                    .background(WOWColor.forest, in: RoundedRectangle(cornerRadius: WOWRadius.button, style: .continuous))
                    .foregroundStyle(WOWColor.cream)
                }
                .buttonStyle(.plain)
                .disabled(!canSubmit || isBusy)
                .opacity(canSubmit ? 1 : 0.5)

                if let successMessage {
                    Text(successMessage)
                        .font(.footnote)
                        .foregroundStyle(WOWTheme.accent)
                    Button("回登入頁") { dismiss() }
                        .font(.footnote.weight(.semibold))
                }
                if let errorMessage {
                    Text(errorMessage)
                        .font(.footnote)
                        .foregroundStyle(.red)
                }
            }
            .padding(WOWSpacing.md)
        }
        .background(WOWTheme.background.ignoresSafeArea())
        .navigationTitle("重設密碼")
        .navigationBarTitleDisplayMode(.inline)
    }

    private var canSubmit: Bool {
        !token.trimmingCharacters(in: .whitespaces).isEmpty
            && newPassword.count >= 8
            && newPassword == confirmPassword
    }

    private func submit() async {
        guard !isBusy else { return }
        isBusy = true
        errorMessage = nil
        successMessage = nil
        defer { isBusy = false }

        do {
            let response = try await WOWService.shared.resetPassword(
                token: token.trimmingCharacters(in: .whitespaces),
                newPassword: newPassword,
                confirmPassword: confirmPassword
            )
            successMessage = response.message ?? "密碼更新成功，請重新登入"
            // 後端會撤銷所有 session，本機狀態同步清掉。
            session.clearLocalSession()
            token = ""
            newPassword = ""
            confirmPassword = ""
        } catch {
            errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }
    }
}

#Preview {
    NavigationStack {
        ResetPasswordView()
    }
}
