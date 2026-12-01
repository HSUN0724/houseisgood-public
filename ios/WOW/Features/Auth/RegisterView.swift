import SwiftUI

/// 註冊流程：Email → 驗證碼 → 基本資料。
/// 後端把流程憑證放在 HttpOnly cookie（/api/register），所以不用自己保存 token。
struct RegisterView: View {
    var onCompleted: () -> Void = {}

    private enum Step: Int {
        case email, code, profile
    }

    @State private var step: Step = .email
    @State private var email = ""
    @State private var code = ""
    @State private var nickname = ""
    @State private var password = ""
    @State private var confirmPassword = ""
    @State private var agreeTerms = false
    @State private var showsPassword = false
    @State private var isBusy = false
    @State private var errorMessage: String?
    @State private var infoMessage: String?

    @State private var session = SessionStore.shared
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: WOWSpacing.lg) {
                progress
                switch step {
                case .email: emailStep
                case .code: codeStep
                case .profile: profileStep
                }

                if let infoMessage {
                    Text(infoMessage)
                        .font(.footnote)
                        .foregroundStyle(WOWTheme.accent)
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
        .navigationTitle("註冊")
        .navigationBarTitleDisplayMode(.inline)
    }

    // MARK: - Steps

    private var progress: some View {
        HStack(spacing: WOWSpacing.sm) {
            ForEach(0..<3, id: \.self) { index in
                Capsule()
                    .fill(index <= step.rawValue ? WOWColor.forest : WOWColor.forest.opacity(0.15))
                    .frame(height: 4)
            }
        }
    }

    private var emailStep: some View {
        VStack(alignment: .leading, spacing: WOWSpacing.md) {
            title("先確認你的 Email", subtitle: "我們會寄一組 6 位數驗證碼。")
            field("you@example.com", text: $email, contentType: .emailAddress, keyboard: .emailAddress)
            primaryButton("發送驗證碼", isBusy: isBusy, enabled: !email.isEmpty) {
                Task { await sendCode() }
            }
        }
    }

    private var codeStep: some View {
        VStack(alignment: .leading, spacing: WOWSpacing.md) {
            title("輸入驗證碼", subtitle: "已寄到 \(email)")
            field("6 位數驗證碼", text: $code, contentType: .oneTimeCode, keyboard: .numberPad)
                .onChange(of: code) { _, newValue in
                    code = String(newValue.filter(\.isNumber).prefix(6))
                }
            primaryButton("驗證", isBusy: isBusy, enabled: code.count == 6) {
                Task { await verifyCode() }
            }
            Button("重新寄送驗證碼") {
                Task { await sendCode() }
            }
            .font(.footnote)
            .disabled(isBusy)
        }
    }

    private var profileStep: some View {
        VStack(alignment: .leading, spacing: WOWSpacing.md) {
            title("建立帳號", subtitle: "密碼至少 8 碼，需包含英文字母與數字。")
            field("暱稱", text: $nickname, contentType: .nickname)

            HStack(spacing: WOWSpacing.sm) {
                Group {
                    if showsPassword {
                        TextField("密碼", text: $password)
                    } else {
                        SecureField("密碼", text: $password)
                    }
                }
                .textContentType(.newPassword)
                Button {
                    showsPassword.toggle()
                } label: {
                    Image(systemName: showsPassword ? "eye.slash" : "eye")
                        .foregroundStyle(.secondary)
                }
                .buttonStyle(.plain)
            }
            .padding(14)
            .wowCard()

            SecureField("確認密碼", text: $confirmPassword)
                .textContentType(.newPassword)
                .padding(14)
                .wowCard()

            Toggle("我同意服務條款與隱私權政策", isOn: $agreeTerms)
                .tint(WOWColor.forest)

            primaryButton("完成註冊", isBusy: isBusy, enabled: canSubmit) {
                Task { await finish() }
            }
        }
    }

    private var canSubmit: Bool {
        !nickname.trimmingCharacters(in: .whitespaces).isEmpty
            && password.count >= 8
            && password == confirmPassword
            && agreeTerms
    }

    // MARK: - Actions

    private func sendCode() async {
        guard !isBusy else { return }
        isBusy = true
        errorMessage = nil
        infoMessage = nil
        defer { isBusy = false }

        do {
            let response = try await WOWService.shared.sendRegisterCode(email: email.trimmingCharacters(in: .whitespaces))
            infoMessage = response.message
            step = .code
        } catch {
            errorMessage = message(from: error)
        }
    }

    private func verifyCode() async {
        guard !isBusy else { return }
        isBusy = true
        errorMessage = nil
        defer { isBusy = false }

        do {
            _ = try await WOWService.shared.verifyRegisterCode(email: email.trimmingCharacters(in: .whitespaces), code: code)
            infoMessage = "驗證成功，請繼續填寫資料"
            step = .profile
        } catch {
            errorMessage = message(from: error)
        }
    }

    private func finish() async {
        guard !isBusy else { return }
        isBusy = true
        errorMessage = nil
        defer { isBusy = false }

        let trimmedEmail = email.trimmingCharacters(in: .whitespaces)
        do {
            _ = try await WOWService.shared.register(
                nickname: nickname.trimmingCharacters(in: .whitespaces),
                email: trimmedEmail,
                password: password,
                confirmPassword: confirmPassword,
                agreeTerms: agreeTerms
            )
            // 註冊端點不會建立 session，順手幫使用者登入。
            try await session.login(email: trimmedEmail, password: password, rememberMe: false)
            onCompleted()
        } catch {
            errorMessage = message(from: error)
        }
    }

    // MARK: - Pieces

    private func title(_ text: String, subtitle: String) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(text)
                .font(.title3.weight(.bold))
                .foregroundStyle(WOWTheme.title)
            Text(subtitle)
                .font(.footnote)
                .foregroundStyle(.secondary)
        }
    }

    private func field(
        _ placeholder: String,
        text: Binding<String>,
        contentType: UITextContentType? = nil,
        keyboard: UIKeyboardType = .default
    ) -> some View {
        TextField(placeholder, text: text)
            .textContentType(contentType)
            .keyboardType(keyboard)
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
            .padding(14)
            .wowCard()
    }

    private func primaryButton(_ title: String, isBusy: Bool, enabled: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack {
                Spacer()
                if isBusy {
                    ProgressView().tint(WOWColor.cream)
                }
                Text(isBusy ? "處理中…" : title)
                    .fontWeight(.semibold)
                Spacer()
            }
            .padding(.vertical, 14)
            .background(WOWColor.forest, in: RoundedRectangle(cornerRadius: WOWRadius.button, style: .continuous))
            .foregroundStyle(WOWColor.cream)
        }
        .buttonStyle(.plain)
        .disabled(!enabled || isBusy)
        .opacity(enabled ? 1 : 0.5)
    }

    private func message(from error: Error) -> String {
        (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
    }
}

#Preview {
    NavigationStack {
        RegisterView()
    }
}
