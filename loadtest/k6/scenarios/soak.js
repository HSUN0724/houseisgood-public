import { TARGET_RPS, MAX_VUS, THRESHOLDS } from "../config.js";
import { send } from "../lib/http.js";
import { pickRequest } from "../lib/payloads.js";

// 長時間穩定：固定在 TARGET_RPS（預設 5），預設 30 分鐘。
// 觀察記憶體、連線池、慢查詢是否隨時間劣化。
const T = Math.max(1, Math.round(TARGET_RPS));
const DURATION = __ENV.DURATION || "30m";

export const options = {
  scenarios: {
    soak: {
      executor: "constant-arrival-rate",
      rate: T,
      timeUnit: "1s",
      duration: DURATION,
      preAllocatedVUs: Math.max(5, Math.ceil(T * 2)),
      maxVUs: MAX_VUS,
      gracefulStop: "30s",
    },
  },
  thresholds: THRESHOLDS,
  discardResponseBodies: true,
};

export default function () {
  send(pickRequest());
}
