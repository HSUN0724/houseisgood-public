import http from "k6/http";
import { check } from "k6";

import { BASE_URL, HTTP_PARAMS } from "../config.js";

// 單一請求送出點：統一加上 kind 標籤，讓 config.js 的分端點門檻生效。
export function send(req) {
  const params = { ...HTTP_PARAMS, tags: { kind: req.kind } };
  const url = `${BASE_URL}${req.path}`;

  const res =
    req.method === "GET"
      ? http.get(url, params)
      : http.post(url, JSON.stringify(req.body || {}), params);

  check(res, {
    "status is 200": (r) => r.status === 200,
  });
  return res;
}
