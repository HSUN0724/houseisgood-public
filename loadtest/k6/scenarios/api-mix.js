import { TARGET_RPS, MAX_VUS, THRESHOLDS } from "../config.js";
import { send } from "../lib/http.js";
import { pickRequest } from "../lib/payloads.js";

// 容量基準：以 TARGET_RPS 為 100%，分四階爬升，每階停留觀察。
// 這是「找目前容量與 SLO 邊界」的主要情境，不會超過目標負載。
const T = Math.max(1, Math.round(TARGET_RPS));

export const options = {
  scenarios: {
    api_mix: {
      executor: "ramping-arrival-rate",
      startRate: Math.max(1, Math.round(T * 0.25)),
      timeUnit: "1s",
      stages: [
        { duration: "1m", target: Math.max(1, Math.round(T * 0.25)) },
        { duration: "2m", target: Math.max(1, Math.round(T * 0.25)) },
        { duration: "1m", target: Math.max(1, Math.round(T * 0.5)) },
        { duration: "2m", target: Math.max(1, Math.round(T * 0.5)) },
        { duration: "1m", target: Math.max(1, Math.round(T * 0.75)) },
        { duration: "2m", target: Math.max(1, Math.round(T * 0.75)) },
        { duration: "1m", target: T },
        { duration: "3m", target: T },
        { duration: "30s", target: 0 },
      ],
      preAllocatedVUs: Math.max(5, Math.ceil(T * 1.5)),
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
