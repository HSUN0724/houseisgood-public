import Foundation

/// 首頁行政區選單用的靜態清單，順序與 `wow_site/frontend/lib/districts-by-city.ts` 一致。
/// 後端 `/api/meta` 有回傳行政區時會再取交集，避免選到沒有房源的區。
enum HomeDistrictCatalog {
    static let groups: [(city: String, districts: [String])] = [
        (
            "台北市",
            [
                "大安區", "中山區", "信義區", "士林區", "內湖區", "松山區",
                "北投區", "中正區", "萬華區", "大同區", "南港區", "文山區",
            ]
        ),
        (
            "新北市",
            [
                "板橋區", "三重區", "中和區", "永和區", "新莊區", "新店區",
                "樹林區", "鶯歌區", "三峽區", "淡水區", "汐止區", "瑞芳區",
                "土城區", "蘆洲區", "五股區", "泰山區", "林口區", "深坑區",
                "石碇區", "坪林區", "三芝區", "石門區", "八里區", "平溪區",
                "雙溪區", "貢寮區", "金山區", "萬里區", "烏來區",
            ]
        ),
    ]

    static var all: [String] {
        groups.flatMap(\.districts)
    }

    /// 只保留後端實際有的行政區；`available` 為空時代表 meta 還沒載入，先顯示全部。
    static func filtered(available: [String]) -> [(city: String, districts: [String])] {
        guard !available.isEmpty else { return groups }
        let known = Set(available)
        return groups
            .map { ($0.city, $0.districts.filter(known.contains)) }
            .filter { !$0.1.isEmpty }
    }
}
