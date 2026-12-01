import AppIntents
import Foundation

/// 「問 WOW 挖屋 大安區有電梯的套房大概多少錢」
///
/// 走既有的 `POST /api/assistant/chat`（SSE），把最後一則助手訊息朗讀出來。
struct AskWowCatIntent: AppIntent {
    static let title: LocalizedStringResource = "問 WOW 貓"
    static let description = IntentDescription("用一句話問 WOW 貓租屋問題。")
    static let openAppWhenRun = false

    @Parameter(title: "問題", requestValueDialog: "想問什麼？")
    var question: String

    private let service: WOWService

    init() {
        self.service = .shared
    }

    init(service: WOWService) {
        self.service = service
    }

    static var parameterSummary: some ParameterSummary {
        Summary("問 WOW 貓 \(\.$question)")
    }

    func perform() async throws -> some IntentResult & ProvidesDialog {
        let trimmed = question.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            throw IntentError.empty("要問什麼呢？")
        }

        let answer: String
        do {
            answer = try await withIntentTimeout(seconds: 25) {
                try await service.assistantAnswer(trimmed)
            }
        } catch let error as APIError where error.isUnauthorized {
            throw IntentError.needsLogin
        } catch let error as IntentError {
            throw error
        } catch {
            throw IntentError.network
        }

        return .result(dialog: IntentDialog(stringLiteral: SpokenAnswer.shorten(answer)))
    }
}

/// Siri 一次唸太長會讓人聽不下去，所以截到第一個段落、最多 200 字。
enum SpokenAnswer {
    static let limit = 200

    static func shorten(_ text: String) -> String {
        let cleaned = text
            .replacingOccurrences(of: "**", with: "")
            .replacingOccurrences(of: "###", with: "")
            .replacingOccurrences(of: "\n\n", with: "。")
            .replacingOccurrences(of: "\n", with: "，")
            .trimmingCharacters(in: .whitespacesAndNewlines)

        guard cleaned.count > limit else { return cleaned }
        let cut = cleaned.prefix(limit)
        if let end = cut.lastIndex(of: "。") {
            return String(cleaned[cleaned.startIndex...end])
        }
        return String(cut) + "……詳細內容在 App 裡。"
    }
}
