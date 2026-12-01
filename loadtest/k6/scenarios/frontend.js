import http from "k6/http";
import { check } from "k6";

import { FRONTEND_URL, TARGET_RPS, THRESHOLDS } from "../config.js";
import { LISTING_IDS } from "../lib/payloads.js";

// 前端體驗：走 nginx 入口，量 HTML 的 TTFB（http_req_waiting）與 API。
// 這些頁面是 client component，HTML 只是殼；真正的資料由 /api/search 補上，
// 所以每個 session 除了頁面外，再打一次搜尋 API。
//
// 註：這不是完整瀏覽器渲染（沒有 JS 執行）。LCP/CLS 需另外用
// Playwright 或 k6 browser 量，見 README。
const T = Math.max(1, Math.round(TARGET_RPS));

function page(path, kind) {
  const res = http.get(`${FRONTEND_URL}${path}`, {
    tags: { kind },
    timeout: "30s",
  });
  check(res, {
    "page status is 200": (r) => r.status === 200,
    "page looks like html": (r) =>
      typeof r.body === "string" && r.body.includes("<!DOCTYPE html>"),
  });
  return res;
}

export const options = {
  scenarios: {
    frontend: {
      executor: "constant-arrival-rate",
      rate: T,
      timeUnit: "1s",
      duration: __ENV.DURATION || "5m",
      preAllocatedVUs: Math.max(3, T * 2),
      maxVUs: Math.max(10, T * 4),
      gracefulStop: "30s",
    },
  },
  thresholds: {
    ...THRESHOLDS,
    "http_req_waiting{kind:page_home}": ["p(95)<500", "p(99)<1000"],
    "http_req_waiting{kind:page_search}": ["p(95)<500", "p(99)<1000"],
    "http_req_waiting{kind:page_listing}": ["p(95)<800", "p(99)<1500"],
  },
  discardResponseBodies: false,
};

export default function () {
  const roll = Math.random();
  if (roll < 0.5) {
    page("/", "page_home");
  } else if (roll < 0.8) {
    page("/search", "page_search");
  } else {
    page(`/listing/${LISTING_IDS[Math.floor(Math.random() * LISTING_IDS.length)]}`, "page_listing");
  }

  // 頁面載入後，前端會呼叫搜尋 API（同源，經 Next rewrite 到後端）。
  http.post(
    `${FRONTEND_URL}/api/search`,
    JSON.stringify({ page: 1, page_size: 18 }),
    {
      headers: { "Content-Type": "application/json" },
      tags: { kind: "search" },
      timeout: "30s",
    }
  );
}
