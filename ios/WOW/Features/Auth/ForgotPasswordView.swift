import SwiftUI

/// 忘記密碼：只寄送重設連結，不論信箱是否存在都顯示相同訊息。
struct ForgotPasswordView: View {
    @State private var email = ""
    @State private var isBusy = false
    @State private var resultMessage: String?
    @State private var errorMessage: String?
    @State private var showsResetForm = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: WOWSpacing.md) {
                Text("重設密碼")
                    .font(.title3.weight(.bold))
                    .foregroundStyle(WOWTheme.title)
                Text("輸入註冊時的 Email，我們會寄出重設連結。")
                    .font(.footnote)
                    .foregroundStyle(.secondary)

                TextField("you@example.com", text: $email)
                    .textContentType(.emailAddress)
                    .keyboardType(.emailAddress)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .padding(14)
                    .wowCard()

                Button {
                    Task { await submit() }
                } label: {
                    HStack {
                        Spacer()
                        if isBusy { ProgressView().tint(WOWColor.cream) }
                        Text(isBusy ? "寄送中…" : "寄送重設連結")
                            .fontWeight(.semibold)
                        Spacer()
                    }
                    .padding(.vertical, 14)
                    .background(WOWColor.forest, in: RoundedRectangle(cornerRadius: WOWRadius.button, style: .continuous))
                    .foregroundStyle(WOWColor.cream)
                }
                .buttonStyle(.plain)
                .disabled(email.isEmpty || isBusy)
                .opacity(email.isEmpty ? 0.5 : 1)

                if let resultMessage {
                    Text(resultMessage)
                        .font(.footnote)
                        .foregroundStyle(WOWTheme.accent)
                }
                if let errorMessage {
                    Text(errorMessage)
                        .font(.footnote)
                        .foregroundStyle(.red)
                }

                Divider().padding(.vertical, WOWSpacing.sm)

                Text("已經有重設連結裡的一次性代碼？")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                Button("直接輸入代碼重設") {
                    showsResetForm = true
                }
                .font(.footnote.weight(.semibold))
            }
            .padding(WOWSpacing.md)
        }
        .background(WOWTheme.background.ignoresSafeArea())
        .navigationTitle("忘記密碼")
        .navigationBarTitleDisplayMode(.inline)
        .navigationDestination(isPresented: $showsResetForm) {
            ResetPasswordView()
        }
    }

    private func submit() async {
        guard !isBusy else { return }
        isBusy = true
        errorMessage = nil
        resultMessage = nil
        defer { isBusy = false }

        do {
            let response = try await WOWService.shared.forgotPassword(
                email: email.trimmingCharacters(in: .whitespaces)
            )
            resultMessage = response.message ?? "若此電子郵件存在，我們已寄出重設連結"
        } catch {
            errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }
    }
}

#Preview {
    NavigationStack {
        ForgotPasswordView()
    }
}
