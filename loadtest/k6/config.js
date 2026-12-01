// 共用設定：所有情境都從這裡取得 base URL、目標 RPS 與門檻。
//
// 預設打「後端直連」量 API 容量；前端體驗請用 FRONTEND_URL（nginx 入口）。

export const BASE_URL = __ENV.BASE_URL || "http://172.16.0.10:8000";
export const FRONTEND_URL = __ENV.FRONTEND_URL || "https://wow.idv.tw";

// TARGET_RPS 是「目標負載」，不是壓測上限。stress 會從這個值往上加。
export const TARGET_RPS = Number(__ENV.TARGET_RPS || 10);
export const MAX_VUS = Number(__ENV.MAX_VUS || 200);

// 正式站的硬性門檻。任一門檻被突破，k6 會回傳非 0 結束碼；
// abortOnFail 的兩條會在壓測途中直接停止，避免把站打垮。
export const THRESHOLDS = {
  checks: ["rate>0.99"],

  http_req_failed: [
    { threshold: "rate<0.005", abortOnFail: true, delayAbortEval: "30s" },
  ],
  http_req_duration: [
    { threshold: "p(95)<1000", abortOnFail: true, delayAbortEval: "30s" },
    { threshold: "p(99)<3000", abortOnFail: true, delayAbortEval: "30s" },
  ],

  // 一般搜尋：維運文件目標 300ms。
  "http_req_duration{kind:search}": ["p(95)<300", "p(99)<800"],
  // 地標搜尋在 Python 算距離，放寬但仍需觀察。
  "http_req_duration{kind:search_near}": ["p(95)<500", "p(99)<1200"],
  // 地圖一次回最多 3,000 個 marker，回應體大。
  "http_req_duration{kind:search_map}": ["p(95)<800", "p(99)<2000"],
  "http_req_duration{kind:search_rank}": ["p(95)<500", "p(99)<1200"],
  "http_req_duration{kind:listing}": ["p(95)<300", "p(99)<800"],
  "http_req_duration{kind:rent_median}": ["p(95)<500", "p(99)<1200"],
  "http_req_duration{kind:meta}": ["p(95)<200", "p(99)<500"],
  "http_req_duration{kind:health}": ["p(95)<100", "p(99)<300"],
};

export const HTTP_PARAMS = {
  headers: { "Content-Type": "application/json" },
  timeout: "30s",
};
