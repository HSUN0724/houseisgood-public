import Foundation
import Observation

@MainActor
@Observable
final class AssistantViewModel {
    private(set) var messages: [ChatMessageModel] = []
    private(set) var conversationId: Int?
    private(set) var title = "WOW 貓"
    private(set) var steps: [String] = []
    private(set) var isStreaming = false
    private(set) var conversations: [ConversationSummary] = []
    private(set) var isLoadingConversations = false
    var input = ""
    var errorMessage: String?
    var needsLogin = false

    private let service: WOWService

    init(service: WOWService = .shared) {
        self.service = service
    }

    var canSend: Bool {
        !input.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !isStreaming
    }

    func send() async {
        let text = input.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty, !isStreaming else { return }

        errorMessage = nil
        needsLogin = false
        input = ""
        steps = []
        isStreaming = true
        messages.append(ChatMessageModel(id: Int(Date().timeIntervalSince1970 * 1000), role: "user", content: text))
        defer {
            isStreaming = false
            steps = []
        }

        do {
            let stream = service.assistantStream(
                ChatPayload(conversationId: conversationId, message: text)
            )
            for try await event in stream {
                switch event.type {
                case "status":
                    if let label = event.label {
                        steps.append(label)
                    }
                case "result":
                    if let id = event.conversationId { conversationId = id }
                    if let newTitle = event.title { title = newTitle }
                    if let stored = event.messages {
                        messages = stored.map(ChatMessageModel.init)
                    }
                case "error":
                    errorMessage = event.detail ?? "助手暫時無法回覆"
                default:
                    break
                }
            }
        } catch let error as APIError where error.isUnauthorized {
            needsLogin = true
            errorMessage = "請先登入再使用 AI 助手"
        } catch is CancellationError {
            // 使用者離開畫面。
        } catch {
            errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }
    }

    func loadConversation(id: Int) async {
        guard !isStreaming else { return }
        do {
            let detail = try await service.conversation(id: id)
            conversationId = detail.id
            title = detail.title
            messages = detail.messages.map(ChatMessageModel.init)
            errorMessage = nil
        } catch let error as APIError where error.isUnauthorized {
            needsLogin = true
        } catch {
            errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }
    }

    func refreshConversations() async {
        guard !isLoadingConversations else { return }
        isLoadingConversations = true
        defer { isLoadingConversations = false }
        conversations = (try? await service.conversations()) ?? conversations
    }

    func deleteConversation(id: Int) async {
        try? await service.deleteConversation(id: id)
        conversations.removeAll { $0.id == id }
        if conversationId == id {
            newChat()
        }
    }

    func relax(kind: String) async {
        guard let conversationId, !isStreaming else { return }
        isStreaming = true
        errorMessage = nil
        defer { isStreaming = false }

        do {
            let result = try await service.relax(conversationId: conversationId, kind: kind)
            title = result.title
            messages = result.messages.map(ChatMessageModel.init)
        } catch {
            errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }
    }

    func loadMore(messageID: Int) async {
        guard let conversationId, !isStreaming else { return }
        guard let index = messages.firstIndex(where: { $0.id == messageID }) else { return }

        let current = messages[index].cards.count
        let page = current / 18 + 1
        do {
            let result = try await service.moreCards(
                conversationId: conversationId,
                messageId: messageID,
                page: page
            )
            let existing = Set(messages[index].cards.map(\.id))
            messages[index].cards.append(contentsOf: result.items.filter { !existing.contains($0.id) })
            messages[index].cardsTotal = result.total
        } catch {
            errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        }
    }

    func newChat() {
        conversationId = nil
        title = "WOW 貓"
        messages = []
        steps = []
        errorMessage = nil
        input = ""
    }
}
