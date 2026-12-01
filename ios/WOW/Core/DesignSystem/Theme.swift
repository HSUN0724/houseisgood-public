import SwiftUI

/// 與 `wow_site/frontend/tailwind.config.ts` 對齊的原始色票。
/// 這些是固定色，用在品牌區塊（綠色 hero、金色點綴）。
enum WOWColor {
    static let forest = Color(hex: 0x123D2C)
    static let forestSoft = Color(hex: 0x1E6B4C)
    static let gold = Color(hex: 0xF0B93B)
    static let cream = Color(hex: 0xFBF3E2)
    static let creamCard = Color(hex: 0xFDF9F0)
    static let night = Color(hex: 0x0B1210)
    static let nightCard = Color(hex: 0x111A17)
    static let nightSoft = Color(hex: 0x0E1613)
    static let nightBorder = Color(hex: 0x25332D)
    static let surface = Color(hex: 0xFAFAFA)
}

/// 語意色：跟隨系統淺色／深色外觀。
/// 對照 tailwind：light 用 cream 系列，dark 用 night 系列。
enum WOWTheme {
    /// 頁面底色。
    static let background = dynamic(light: 0xFBF3E2, dark: 0x0B1210)
    /// 卡片底色。
    static let card = dynamic(light: 0xFDF9F0, dark: 0x111A17)
    /// 卡片邊框。
    static let border = dynamic(light: 0x123D2C, lightAlpha: 0.12, dark: 0x25332D, darkAlpha: 1)
    /// 標題與主要文字（淺色深綠、深色奶油白）。
    static let title = dynamic(light: 0x123D2C, dark: 0xFBF3E2)
    /// 次要強調（圖示、連結）。
    static let accent = dynamic(light: 0x1E6B4C, dark: 0xF0B93B)
    /// skeleton 區塊。
    static let skeleton = dynamic(light: 0x123D2C, lightAlpha: 0.10, dark: 0xFBF3E2, darkAlpha: 0.10)

    private static func dynamic(
        light: UInt32,
        lightAlpha: Double = 1,
        dark: UInt32,
        darkAlpha: Double = 1
    ) -> Color {
        Color(uiColor: UIColor { traits in
            traits.userInterfaceStyle == .dark
                ? UIColor(hex: dark, alpha: darkAlpha)
                : UIColor(hex: light, alpha: lightAlpha)
        })
    }
}

extension Color {
    /// 以 0xRRGGBB 建立顏色，方便直接對照 Tailwind token。
    init(hex: UInt32, opacity: Double = 1) {
        self.init(
            .sRGB,
            red: Double((hex >> 16) & 0xFF) / 255,
            green: Double((hex >> 8) & 0xFF) / 255,
            blue: Double(hex & 0xFF) / 255,
            opacity: opacity
        )
    }
}

extension UIColor {
    convenience init(hex: UInt32, alpha: Double = 1) {
        self.init(
            red: CGFloat((hex >> 16) & 0xFF) / 255,
            green: CGFloat((hex >> 8) & 0xFF) / 255,
            blue: CGFloat(hex & 0xFF) / 255,
            alpha: CGFloat(alpha)
        )
    }
}

/// 排版節奏沿用 Tailwind 的 4pt 系統，只保留常用階層。
enum WOWSpacing {
    static let xs: CGFloat = 4
    static let sm: CGFloat = 8
    static let md: CGFloat = 16
    static let lg: CGFloat = 24
    static let xl: CGFloat = 32
}

enum WOWRadius {
    static let card: CGFloat = 22
    static let button: CGFloat = 15
    static let chip: CGFloat = 999
}

extension View {
    /// 對應網站 `card` class：圓角、細邊框、奶油底（深色為 night-card）。
    func wowCard() -> some View {
        self
            .background(WOWTheme.card, in: RoundedRectangle(cornerRadius: WOWRadius.card, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: WOWRadius.card, style: .continuous)
                    .stroke(WOWTheme.border, lineWidth: 1)
            )
    }
}
