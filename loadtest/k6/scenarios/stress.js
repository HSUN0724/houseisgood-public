import { TARGET_RPS, MAX_VUS, THRESHOLDS } from "../config.js";
import { send } from "../lib/http.js";
import { pickRequest } from "../lib/payloads.js";

// 找斷點：從目標負載開始，每 2 分鐘 +25%，最多到 3 倍目標。
// 目標 RPS 由 TARGET_RPS 控制；MAX_VUS 是最後一道保險。
// 任一條 abortOnFail 門檻被突破時，k6 會自己停。
const T = Math.max(1, Math.round(TARGET_RPS));

export const options = {
  scenarios: {
    breakpoint: {
      executor: "ramping-arrival-rate",
      startRate: T,
      timeUnit: "1s",
      stages: [
        { duration: "1m", target: T },
        { duration: "2m", target: T },
        { duration: "2m", target: Math.round(T * 1.25) },
        { duration: "2m", target: Math.round(T * 1.5) },
        { duration: "2m", target: Math.round(T * 2) },
        { duration: "2m", target: Math.round(T * 2.5) },
        { duration: "2m", target: Math.round(T * 3) },
        { duration: "30s", target: 0 },
      ],
      preAllocatedVUs: Math.max(10, Math.ceil(T * 2)),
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
