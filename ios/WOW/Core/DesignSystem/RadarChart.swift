import SwiftUI

struct RadarSeries: Identifiable {
    let id = UUID()
    let name: String
    let color: Color
    /// 0…100；nil 代表沒有資料，會當成 0 但仍保留軸。
    let values: [Double?]
}

/// 自製雷達圖：不依賴 Swift Charts 的 Radar（iOS 17 沒有內建）。
struct RadarChart: View {
    let labels: [String]
    let series: [RadarSeries]
    var height: CGFloat = 260

    var body: some View {
        ZStack {
            GeometryReader { proxy in
                let size = min(proxy.size.width, proxy.size.height)
                let center = CGPoint(x: proxy.size.width / 2, y: proxy.size.height / 2)
                let radius = size * 0.34
                let count = max(labels.count, 3)

                ZStack {
                    // 背景網格
                    ForEach([0.25, 0.5, 0.75, 1.0], id: \.self) { level in
                        polygon(center: center, radius: radius * level, count: count)
                            .stroke(WOWTheme.border, lineWidth: 1)
                    }

                    // 輻條
                    ForEach(0..<count, id: \.self) { index in
                        Path { path in
                            path.move(to: center)
                            path.addLine(to: point(index: index, of: count, center: center, radius: radius))
                        }
                        .stroke(WOWTheme.border, lineWidth: 1)
                    }

                    // 資料
                    ForEach(series) { item in
                        let points = points(for: item, center: center, radius: radius, count: count)
                        polygonPath(points)
                            .fill(item.color.opacity(0.16))
                        polygonPath(points)
                            .stroke(item.color, style: StrokeStyle(lineWidth: 2, lineJoin: .round))
                        ForEach(Array(points.enumerated()), id: \.offset) { _, point in
                            Circle()
                                .fill(item.color)
                                .frame(width: 5, height: 5)
                                .position(point)
                        }
                    }

                    // 軸標籤
                    ForEach(Array(labels.enumerated()), id: \.offset) { index, label in
                        let position = point(index: index, of: count, center: center, radius: radius * 1.24)
                        Text(label)
                            .font(.caption2)
                            .foregroundStyle(.secondary)
                            .position(position)
                    }
                }
            }
        }
        .frame(height: height)
    }

    private func polygon(center: CGPoint, radius: CGFloat, count: Int) -> Path {
        var path = Path()
        for index in 0..<count {
            let point = point(index: index, of: count, center: center, radius: radius)
            if index == 0 {
                path.move(to: point)
            } else {
                path.addLine(to: point)
            }
        }
        path.closeSubpath()
        return path
    }

    private func points(for series: RadarSeries, center: CGPoint, radius: CGFloat, count: Int) -> [CGPoint] {
        (0..<count).map { index in
            let raw = index < series.values.count ? (series.values[index] ?? 0) : 0
            let clamped = min(max(raw, 0), 100) / 100
            return point(index: index, of: count, center: center, radius: radius * clamped)
        }
    }

    private func polygonPath(_ points: [CGPoint]) -> Path {
        var path = Path()
        guard let first = points.first else { return path }
        path.move(to: first)
        for point in points.dropFirst() {
            path.addLine(to: point)
        }
        path.closeSubpath()
        return path
    }

    private func point(index: Int, of count: Int, center: CGPoint, radius: CGFloat) -> CGPoint {
        let angle = (Double(index) / Double(count)) * 2 * .pi - .pi / 2
        return CGPoint(
            x: center.x + CGFloat(cos(angle)) * radius,
            y: center.y + CGFloat(sin(angle)) * radius
        )
    }
}

#Preview {
    RadarChart(
        labels: ["交通", "設備", "空間", "租金"],
        series: [
            RadarSeries(name: "A", color: WOWColor.forest, values: [80, 60, 40, 90]),
            RadarSeries(name: "B", color: WOWColor.gold, values: [50, 90, 70, 30]),
        ]
    )
    .padding()
}
