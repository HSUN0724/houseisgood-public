import { check, sleep } from "k6";

import { THRESHOLDS } from "../config.js";
import { send } from "../lib/http.js";
import { sampleRequests } from "../lib/payloads.js";

// 低風險驗證：每種端點各打幾次，確認 payload、狀態碼與 JSON 形狀。
// 這個情境通過才進入 load / stress / soak。
export const options = {
  scenarios: {
    smoke: {
      executor: "shared-iterations",
      vus: 2,
      iterations: 20,
      maxDuration: "2m",
    },
  },
  thresholds: THRESHOLDS,
  discardResponseBodies: false,
};

export default function () {
  for (const req of sampleRequests()) {
    const res = send(req);

    if (req.kind === "search" || req.kind === "search_rank") {
      const body = res.json();
      check(body, {
        "search has items array": (b) => Array.isArray(b?.items),
        "search has total": (b) => typeof b?.total === "number",
      });
    }

    if (req.kind === "search_near") {
      const body = res.json();
      check(body, {
        "near search has items array": (b) => Array.isArray(b?.items),
      });
    }

    if (req.kind === "search_map") {
      const body = res.json();
      check(body, {
        "map has markers array": (b) => Array.isArray(b?.markers),
        "map has truncated flag": (b) => typeof b?.truncated === "boolean",
      });
    }

    if (req.kind === "listing") {
      const body = res.json();
      check(body, {
        "listing has id": (b) => typeof b?.id === "number",
      });
    }

    if (req.kind === "rent_median") {
      const body = res.json();
      check(body, {
        "rent median has count": (b) => typeof b?.count === "number",
      });
    }

    if (req.kind === "meta") {
      const body = res.json();
      check(body, {
        "meta has districts": (b) => Array.isArray(b?.districts),
      });
    }

    sleep(0.2);
  }
}
