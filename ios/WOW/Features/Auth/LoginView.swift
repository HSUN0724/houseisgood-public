import SwiftUI

struct LoginView: View {
    @State private var session = SessionStore.shared
    @State private var email = ""
    @State private var password = ""
    @State private var rememberMe = false
    @State private var showsPassword = false
    @State private var showsRegister = false
    @State private var showsForgot = false
    @FocusState private var focusedField: Field?

    @Environment(\.dismiss) private var dismiss

    private enum Field { case email, password }

    private var canSubmit: Bool {
        !email.trimmingCharacters(in: .whitespaces).isEmpty && !password.isEmpty
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: WOWSpacing.md) {
                    Text("登入 WOW 挖屋")
                        .font(.system(size: 26, weight: .black))
                        .foregroundStyle(WOWTheme.title)
                    Text("收藏、比較與個人化推薦需要登入。")
                        .font(.footnote)
                        .foregroundStyle(.secondary)

                    VStack(spacing: WOWSpacing.md) {
                        TextField("you@example.com", text: $email)
                            .textContentType(.emailAddress)
                            .keyboardType(.emailAddress)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .focused($focusedField, equals: .email)
                            .submitLabel(.next)
                            .onSubmit { focusedField = .password }
                            .padding(14)
                            .wowCard()

                        HStack(spacing: WOWSpacing.sm) {
                            Group {
                                if showsPassword {
                                    TextField("密碼", text: $password)
                                } else {
                                    SecureField("密碼", text: $password)
                                }
                            }
                            .textContentType(.password)
                            .focused($focusedField, equals: .password)
                            .submitLabel(.go)
                            .onSubmit { submit() }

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

                        Toggle("記住我（30 天）", isOn: $rememberMe)
                            .tint(WOWColor.forest)

                        if let error = session.lastError {
                            Text(error)
                                .font(.footnote)
                                .foregroundStyle(.red)
                                .frame(maxWidth: .infinity, alignment: .leading)
                        }

                        Button(action: submit) {
                            HStack {
                                Spacer()
                                if session.isSubmitting {
                                    ProgressView().tint(WOWColor.cream)
                                }
                                Text(session.isSubmitting ? "登入中…" : "登入")
                                    .fontWeight(.semibold)
                                Spacer()
                            }
                            .padding(.vertical, 14)
                            .background(WOWColor.forest, in: RoundedRectangle(cornerRadius: WOWRadius.button, style: .continuous))
                            .foregroundStyle(WOWColor.cream)
                        }
                        .buttonStyle(.plain)
                        .disabled(!canSubmit || session.isSubmitting)
                        .opacity(canSubmit ? 1 : 0.5)

                        HStack {
                            Button("忘記密碼") { showsForgot = true }
                            Spacer()
                            Button("還沒有帳號？註冊") { showsRegister = true }
                        }
                        .font(.footnote)
                        .padding(.top, WOWSpacing.sm)
                    }
                    .padding(.top, WOWSpacing.sm)
                }
                .padding(WOWSpacing.md)
            }
            .background(WOWTheme.background.ignoresSafeArea())
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("關閉") { dismiss() }
                }
            }
            .onAppear {
                session.lastError = nil
            }
            .navigationDestination(isPresented: $showsRegister) {
                RegisterView(onCompleted: { dismiss() })
            }
            .navigationDestination(isPresented: $showsForgot) {
                ForgotPasswordView()
            }
        }
    }

    private func submit() {
        guard canSubmit else { return }
        focusedField = nil
        Task {
            do {
                try await session.login(email: email, password: password, rememberMe: rememberMe)
                dismiss()
            } catch {
                // 錯誤訊息已寫入 session.lastError，畫面會自動更新。
            }
        }
    }
}

#Preview {
    LoginView()
}
