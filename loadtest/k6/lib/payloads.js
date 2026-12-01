// 真實搜尋條件的請求池。比例依 2026-11-07 的 nginx access log 與
// 前端實際呼叫方式調整；要改流量模型只需改下面的 MIX 權重。

const LISTING_IDS = JSON.parse(open("../data/listing_ids.json"));

const DISTRICTS = [
  "大安區",
  "中山區",
  "信義區",
  "士林區",
  "內湖區",
  "松山區",
  "中正區",
  "萬華區",
  "文山區",
  "板橋區",
  "中和區",
  "新莊區",
];

function pick(list) {
  return list[Math.floor(Math.random() * list.length)];
}

function randomPage() {
  // 大多停在第 1 頁；少量翻頁，避免全部打到同一個 query plan。
  const roll = Math.random();
  if (roll < 0.8) return 1;
  if (roll < 0.95) return Math.floor(Math.random() * 5) + 2;
  return Math.floor(Math.random() * 20) + 6;
}

// ---- 一般搜尋（含首頁推薦） ----------------------------------------------
const GENERAL_CASES = [
  {
    rent_min: 10000,
    rent_max: 25000,
    districts: ["大安區", "中山區"],
    rental_types: [1, 2],
  },
  {
    districts: ["內湖區"],
    bedrooms: 2,
    amenities: [{ label: "has_elevator", role: "required" }],
  },
  {
    rent_min: 5000,
    rent_max: 15000,
    rental_types: [4],
    districts: ["中正區", "萬華區"],
  },
  {
    furniture: [{ label: "dry_wet_separation", role: "preferred" }],
    amenities: [{ label: "has_air_conditioner", role: "required" }],
    renovation_tiers: ["standard"],
  },
  {
    keywords: ["近捷運"],
    rent_max: 20000,
  },
  {
    districts: ["信義區", "松山區"],
    area_min: 15,
    area_max: 40,
    amenities: [{ label: "has_parking", role: "preferred" }],
  },
  {
    rental_types: [2, 3],
    rent_max: 18000,
    bathrooms: 1,
  },
  {
    furniture: [{ label: "bathtub", role: "preferred" }],
    renovation_tiers: ["premium"],
    rent_min: 20000,
  },
];

// 首頁與「無條件」搜尋：最大結果集，用來量 total_count 的聚合成本。
const BROAD_CASES = [
  { page_size: 8, renovation_tiers: ["standard"] },
  { page_size: 18 },
  { page_size: 50 },
];

// 地標搜尋：距離在 Python 計算，是最容易出現長尾的路径。
const NEAR_CASES = [
  { near_places: ["台北車站"], near_distance_m: 500, near_match: "any" },
  { near_places: ["師大夜市", "捷運公館站"], near_distance_m: 1000, near_match: "any" },
  { near_places: ["台北101"], near_distance_m: 300, near_match: "all" },
  { near_places: ["捷運中山站"], near_distance_m: 700, near_match: "any" },
];

const MAP_CASES = [
  {
    bounds: { north: 25.10, south: 25.00, east: 121.60, west: 121.50 },
  },
  {
    districts: ["大安區", "信義區"],
    bounds: { north: 25.05, south: 25.01, east: 121.58, west: 121.52 },
  },
  {
    districts: ["內湖區"],
    bounds: { north: 25.10, south: 25.03, east: 121.62, west: 121.53 },
  },
];

const RANK_CASES = [
  {
    criteria: {
      districts: ["大安區"],
      rent_max: 30000,
      rental_types: [1, 2],
    },
    preferences: {
      version: 1,
      priorities: [
        { key: "elevator", threshold: null },
        { key: "mrt_500", threshold: 500 },
        { key: "area", threshold: 20 },
      ],
    },
  },
  {
    criteria: { rental_types: [1, 2] },
    preferences: {
      version: 1,
      priorities: [
        { key: "bedrooms", threshold: 2 },
        { key: "parking", threshold: null },
        { key: "high_floor", threshold: 3 },
      ],
    },
  },
  {
    criteria: { rent_min: 8000, rent_max: 20000, districts: ["中山區"] },
    preferences: {
      version: 1,
      priorities: [
        { key: "bus_500", threshold: 300 },
        { key: "bathrooms", threshold: 1 },
        { key: "elevator", threshold: null },
        { key: "area", threshold: 10 },
      ],
    },
  },
];

function withPage(criteria) {
  return {
    ...criteria,
    page: randomPage(),
    page_size: criteria.page_size || 18,
  };
}

// ---- 端點混合比例（總和 100） --------------------------------------------
// 48% 一般搜尋、10% 地標、10% 地圖、10% 個人化排名、
// 10% 詳情、5% 租金中位數、5% meta、2% health。
export const MIX = [
  {
    kind: "search",
    weight: 48,
    build() {
      // 20% 走無條件／首頁型查詢，其餘帶一般條件。
      const base = Math.random() < 0.2 ? pick(BROAD_CASES) : pick(GENERAL_CASES);
      return { method: "POST", path: "/api/search", body: withPage(base) };
    },
  },
  {
    kind: "search_near",
    weight: 10,
    build() {
      return {
        method: "POST",
        path: "/api/search",
        body: withPage(pick(NEAR_CASES)),
      };
    },
  },
  {
    kind: "search_map",
    weight: 10,
    build() {
      return {
        method: "POST",
        path: "/api/search/map",
        body: {
          ...pick(MAP_CASES),
          page: 1,
          page_size: 20,
        },
      };
    },
  },
  {
    kind: "search_rank",
    weight: 10,
    build() {
      const c = pick(RANK_CASES);
      return {
        method: "POST",
        path: "/api/search/rank",
        body: { criteria: withPage(c.criteria), preferences: c.preferences },
      };
    },
  },
  {
    kind: "listing",
    weight: 10,
    build() {
      return {
        method: "GET",
        path: `/api/listings/${pick(LISTING_IDS)}`,
      };
    },
  },
  {
    kind: "rent_median",
    weight: 5,
    build() {
      return {
        method: "POST",
        path: "/api/search/rent-median",
        body: withPage(pick(GENERAL_CASES)),
      };
    },
  },
  {
    kind: "meta",
    weight: 5,
    build() {
      return { method: "GET", path: "/api/meta" };
    },
  },
  {
    kind: "health",
    weight: 2,
    build() {
      return { method: "GET", path: "/api/health" };
    },
  },
];

// smoke 用：每一種端點各一筆，確保 payload 沒打錯才開始加壓。
export function sampleRequests() {
  return [
    {
      kind: "search",
      method: "POST",
      path: "/api/search",
      body: withPage(pick(GENERAL_CASES)),
    },
    {
      kind: "search",
      method: "POST",
      path: "/api/search",
      body: withPage(pick(BROAD_CASES)),
    },
    {
      kind: "search_near",
      method: "POST",
      path: "/api/search",
      body: withPage(pick(NEAR_CASES)),
    },
    {
      kind: "search_map",
      method: "POST",
      path: "/api/search/map",
      body: { ...pick(MAP_CASES), page: 1, page_size: 20 },
    },
    {
      kind: "search_rank",
      method: "POST",
      path: "/api/search/rank",
      body: {
        criteria: withPage(RANK_CASES[0].criteria),
        preferences: RANK_CASES[0].preferences,
      },
    },
    {
      kind: "listing",
      method: "GET",
      path: `/api/listings/${LISTING_IDS[0]}`,
    },
    {
      kind: "rent_median",
      method: "POST",
      path: "/api/search/rent-median",
      body: withPage(GENERAL_CASES[0]),
    },
    { kind: "meta", method: "GET", path: "/api/meta" },
    { kind: "health", method: "GET", path: "/api/health" },
  ];
}

export function pickRequest() {
  const roll = Math.random() * 100;
  let cumulative = 0;
  for (const entry of MIX) {
    cumulative += entry.weight;
    if (roll < cumulative) return { kind: entry.kind, ...entry.build() };
  }
  return { kind: "search", ...MIX[0].build() };
}

export { DISTRICTS, LISTING_IDS };
