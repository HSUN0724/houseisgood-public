// 行政區名稱與 backend/schemas/search.py 一致；不依賴房源是否在線。
export const DISTRICTS_BY_CITY = {
  "台北市": [
    "大安區",
    "中山區",
    "信義區",
    "士林區",
    "內湖區",
    "松山區",
    "北投區",
    "中正區",
    "萬華區",
    "大同區",
    "南港區",
    "文山區"
  ],
  "新北市": [
    "板橋區",
    "三重區",
    "中和區",
    "永和區",
    "新莊區",
    "新店區",
    "樹林區",
    "鶯歌區",
    "三峽區",
    "淡水區",
    "汐止區",
    "瑞芳區",
    "土城區",
    "蘆洲區",
    "五股區",
    "泰山區",
    "林口區",
    "深坑區",
    "石碇區",
    "坪林區",
    "三芝區",
    "石門區",
    "八里區",
    "平溪區",
    "雙溪區",
    "貢寮區",
    "金山區",
    "萬里區",
    "烏來區"
  ]
} as const;
export type HomeCity = keyof typeof DISTRICTS_BY_CITY;
export const HOME_DISTRICTS: string[] = Object.values(DISTRICTS_BY_CITY).flat();
