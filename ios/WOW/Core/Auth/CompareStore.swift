import Foundation
import Observation

/// 比較清單（最多 4 筆），存在本機；與網頁的 `compare_ids` 行為一致。
@MainActor
@Observable
final class CompareStore {
    static let shared = CompareStore()
    static let maximum = 4

    private(set) var ids: [Int] = []

    private let key = "compare_ids"

    init() {
        if let data = UserDefaults.standard.data(forKey: key),
           let saved = try? JSONDecoder().decode([Int].self, from: data) {
            ids = saved
        }
    }

    func contains(_ id: Int) -> Bool {
        ids.contains(id)
    }

    var isFull: Bool {
        ids.count >= Self.maximum
    }

    func toggle(_ id: Int) {
        if let index = ids.firstIndex(of: id) {
            ids.remove(at: index)
        } else if !isFull {
            ids.append(id)
        }
        persist()
    }

    func remove(_ id: Int) {
        ids.removeAll { $0 == id }
        persist()
    }

    func clear() {
        ids = []
        persist()
    }

    private func persist() {
        if let data = try? JSONEncoder().encode(ids) {
            UserDefaults.standard.set(data, forKey: key)
        }
    }
}
