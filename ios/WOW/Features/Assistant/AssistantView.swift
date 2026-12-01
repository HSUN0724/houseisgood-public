import SwiftUI

struct AssistantView: View {
    @State private var model = AssistantViewModel()
    @State private var session = SessionStore.shared
    @State private var showsHistory = false
    @State private var showsLogin = false
    @FocusState private var isInputFocused: Bool

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                if !session.isLoggedIn {
                    loginGate
                } else {
                    conversation
                    inputBar
                }
            }
            .background(WOWTheme.background.ignoresSafeArea())
            .navigationTitle(model.title)
            .navigationBarTitleDisplayMode(.inline)
            .navigationDestination(for: Int.self) { ListingDetailView(listingID: $0) }
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button {
                        model.newChat()
                    } label: {
                        Image(systemName: "square.and.pencil")
                    }
                    .accessibilityLabel("新對話")
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button {
                        showsHistory = true
                        Task { await model.refreshConversations() }
                    } label: {
                        Image(systemName: "clock.arrow.circlepath")
                    }
                    .accessibilityLabel("歷史對話")
                }
            }
            .sheet(isPresented: $showsHistory) {
                historySheet
            }
            .sheet(isPresented: $showsLogin) {
                LoginView()
            }
            .toolbar {
                // 多行輸入時鍵盤沒有 Return 可以收，補一顆「完成」。
                ToolbarItemGroup(placement: .keyboard) {
                    Spacer()
                    Button("完成") { isInputFocused = false }
                }
            }
            .onChange(of: session.isLoggedIn) { _, loggedIn in
                if loggedIn { model.needsLogin = false }
            }
            .task {
                #if DEBUG
                // 自動驗收：`-WOWAssistantFocus YES` 直接聚焦輸入框（叫出鍵盤）。
                if UserDefaults.standard.bool(forKey: "WOWAssistantFocus") {
                    isInputFocused = true
                }
                // 自動驗收：`-WOWAssistantMessage "..."` 開啟後直接送出。
                if let message = UserDefaults.standard.string(forKey: "WOWAssistantMessage"),
                   model.messages.isEmpty {
                    model.input = message
                    await model.send()
                }
                #endif
            }
        }
    }

    // MARK: - Conversation

    private var conversation: some View {
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: WOWSpacing.md) {
                    if model.messages.isEmpty {
                        welcome
                    }

                    ForEach(model.messages) { message in
                        messageRow(message)
                            .id(message.id)
                    }

                    if model.isStreaming {
                        streamingRow
                            .id("streaming")
                    }

                    if let error = model.errorMessage {
                        Text(error)
                            .font(.footnote)
                            .foregroundStyle(.red)
                            .frame(maxWidth: .infinity, alignment: .center)
                    }
                }
                .padding(WOWSpacing.md)
            }
            .onChange(of: model.messages.count) { _, _ in
                withAnimation {
                    proxy.scrollTo(model.messages.last?.id, anchor: .bottom)
                }
            }
            .onChange(of: model.steps.count) { _, _ in
                withAnimation {
                    proxy.scrollTo("streaming", anchor: .bottom)
                }
            }
            // 往下滑就收鍵盤；點對話區空白處也收。
            .scrollDismissesKeyboard(.interactively)
            .contentShape(Rectangle())
            .onTapGesture { isInputFocused = false }
        }
    }

    private var welcome: some View {
        VStack(alignment: .leading, spacing: WOWSpacing.sm) {
            Text("嗨，我是 WOW 貓")
                .font(.title3.weight(.bold))
                .foregroundStyle(WOWTheme.title)
            Text("告訴我想住哪裡、預算與在意的條件，我幫你找房源。例如：「大安區 2 萬以內，要有電梯和冷氣」。")
                .font(.footnote)
                .foregroundStyle(.secondary)
                .lineSpacing(4)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(WOWSpacing.md)
        .wowCard()
    }

    @ViewBuilder
    private func messageRow(_ message: ChatMessageModel) -> some View {
        if message.isUser {
            HStack {
                Spacer(minLength: 40)
                Text(message.content)
                    .font(.subheadline)
                    .padding(WOWSpacing.md)
                    .background(WOWColor.forest, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
                    .foregroundStyle(WOWColor.cream)
            }
        } else {
            VStack(alignment: .leading, spacing: WOWSpacing.sm) {
                markdown(message.content)
                    .font(.subheadline)
                    .lineSpacing(3)

                if !message.cards.isEmpty {
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: WOWSpacing.sm) {
                            ForEach(message.cards) { card in
                                assistantCard(card)
                            }
                        }
                        .padding(.vertical, 2)
                    }
                }

                if !message.relaxations.isEmpty {
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: WOWSpacing.sm) {
                            ForEach(message.relaxations) { relaxation in
                                Button {
                                    Task { await model.relax(kind: relaxation.kind) }
                                } label: {
                                    Text("放寬：\(relaxation.description)")
                                        .font(.caption)
                                        .padding(.horizontal, 10)
                                        .padding(.vertical, 6)
                                        .background(WOWColor.gold.opacity(0.25), in: Capsule())
                                        .foregroundStyle(WOWTheme.title)
                                }
                                .buttonStyle(.plain)
                            }
                        }
                    }
                }

                if message.cards.count < message.cardsTotal {
                    Button {
                        Task { await model.loadMore(messageID: message.id) }
                    } label: {
                        Text("載入更多（\(message.cards.count)/\(message.cardsTotal)）")
                            .font(.caption.weight(.semibold))
                    }
                    .disabled(model.isStreaming)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(WOWSpacing.md)
            .wowCard()
        }
    }

    private var streamingStep: some View {
        HStack(spacing: WOWSpacing.sm) {
            ProgressView()
            Text(model.steps.last ?? "WOW 貓思考中…")
                .font(.footnote)
                .foregroundStyle(.secondary)
        }
        .padding(.horizontal, 4)
    }

    private var streamingRow: some View {
        streamingStep
            .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func assistantCard(_ card: ListingCard) -> some View {
        NavigationLink(value: card.id) {
            VStack(alignment: .leading, spacing: 4) {
                AsyncImage(url: card.imageURL) { phase in
                    if case .success(let image) = phase {
                        image.resizable().scaledToFill()
                    } else {
                        WOWColor.gold.opacity(0.15)
                    }
                }
                .frame(width: 140, height: 96)
                .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))

                Text("NT$ \(card.rent.formatted())")
                    .font(.caption.weight(.bold))
                    .foregroundStyle(WOWTheme.title)
                Text(card.title ?? "")
                    .font(.caption2)
                    .lineLimit(2)
                    .frame(width: 140, alignment: .leading)
                    .foregroundStyle(.secondary)
            }
        }
        .buttonStyle(.plain)
    }

    // MARK: - Input

    private var inputBar: some View {
        HStack(spacing: WOWSpacing.sm) {
            TextField("問 WOW 貓…", text: $model.input, axis: .vertical)
                .lineLimit(1...4)
                .focused($isInputFocused)
                .padding(.horizontal, 14)
                .padding(.vertical, 10)
                .background(WOWTheme.card, in: RoundedRectangle(cornerRadius: 20, style: .continuous))
                .overlay(
                    RoundedRectangle(cornerRadius: 20, style: .continuous)
                        .stroke(WOWTheme.border, lineWidth: 1)
                )

            Button {
                isInputFocused = false
                Task { await model.send() }
            } label: {
                Image(systemName: "arrow.up.circle.fill")
                    .font(.system(size: 32))
                    .foregroundStyle(model.canSend ? WOWColor.forest : WOWTheme.border)
            }
            .buttonStyle(.plain)
            .disabled(!model.canSend)
            .accessibilityLabel("送出")
        }
        .padding(.horizontal, WOWSpacing.md)
        .padding(.vertical, WOWSpacing.sm)
        .background(.bar)
    }

    // MARK: - History

    private var historySheet: some View {
        NavigationStack {
            List {
                if model.conversations.isEmpty {
                    Text("還沒有對話紀錄")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
                ForEach(model.conversations) { conversation in
                    Button {
                        Task {
                            await model.loadConversation(id: conversation.id)
                            showsHistory = false
                        }
                    } label: {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(conversation.title)
                                .font(.subheadline)
                                .foregroundStyle(.primary)
                            Text(shortDate(conversation.updatedAt))
                                .font(.caption2)
                                .foregroundStyle(.secondary)
                        }
                    }
                }
                .onDelete { indexSet in
                    let ids = indexSet.map { model.conversations[$0].id }
                    for id in ids {
                        Task { await model.deleteConversation(id: id) }
                    }
                }
            }
            .navigationTitle("歷史對話")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button("新對話") {
                        model.newChat()
                        showsHistory = false
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button("關閉") { showsHistory = false }
                }
            }
        }
    }

    private var loginGate: some View {
        VStack(spacing: WOWSpacing.md) {
            Image(systemName: "sparkles")
                .font(.system(size: 44, weight: .light))
                .foregroundStyle(WOWTheme.accent)
            Text("登入後就能和 WOW 貓對話")
                .font(.headline)
            Text("助手會依你的條件找房、解釋推薦原因，並記住對話。")
                .font(.footnote)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
            Button("登入 / 註冊") { showsLogin = true }
                .buttonStyle(.borderedProminent)
                .tint(WOWColor.forest)
        }
        .padding(WOWSpacing.xl)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    // MARK: - Helpers

    @ViewBuilder
    private func markdown(_ text: String) -> some View {
        if let attributed = try? AttributedString(
            markdown: text,
            options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace)
        ) {
            Text(attributed)
        } else {
            Text(text)
        }
    }

    private func shortDate(_ value: String) -> String {
        guard let date = ISO8601DateFormatter().date(from: value) else { return value }
        return date.formatted(date: .abbreviated, time: .shortened)
    }
}

#Preview {
    AssistantView()
}
