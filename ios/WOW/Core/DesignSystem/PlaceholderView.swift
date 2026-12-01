import SwiftUI

/// 共用空狀態／佔位畫面，等功能補上後逐一替換。
struct PlaceholderView: View {
    let title: String
    let systemImage: String

    var body: some View {
        NavigationStack {
            VStack(spacing: WOWSpacing.md) {
                Image(systemName: systemImage)
                    .font(.system(size: 44, weight: .light))
                    .foregroundStyle(WOWTheme.accent)
                Text(title)
                    .font(.title3.weight(.semibold))
                Text("這個頁面還在施工中")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(WOWTheme.background)
            .navigationTitle(title)
        }
    }
}

#Preview {
    PlaceholderView(title: "收藏", systemImage: "heart")
}
