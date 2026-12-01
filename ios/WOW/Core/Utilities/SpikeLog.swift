#if DEBUG
import Foundation

/// Sprint 0 驗證用：把關鍵結果寫進 App 的 Documents，方便從主機讀取。
/// 只在 DEBUG 建置存在。
enum SpikeLog {
    static func write(_ message: String) {
        let url = URL.documentsDirectory.appending(path: "spike.log")
        let line = "\(Date().formatted(.iso8601)) \(message)\n"
        guard let data = line.data(using: .utf8) else { return }
        if let handle = try? FileHandle(forWritingTo: url) {
            defer { try? handle.close() }
            _ = try? handle.seekToEnd()
            try? handle.write(contentsOf: data)
        } else {
            try? data.write(to: url, options: .atomic)
        }
        print(message)
    }
}
#endif
