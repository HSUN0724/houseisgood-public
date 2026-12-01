import { test, vi } from "vitest";
import assert from "node:assert/strict";
import {
  ApiError,
  api,
  clearSessionCache,
  formatApiError,
  subscribeSession,
} from "./api";

test("keeps JSON requests unchanged and lets the browser set multipart boundaries", async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) });
  vi.stubGlobal("fetch", fetchMock);
  try {
    await api("/api/example", { method: "POST", body: JSON.stringify({ title: "測試" }) });
    assert.equal(fetchMock.mock.calls[0][1].headers["Content-Type"], "application/json");
    const body = new FormData();
    body.append("payload", "{}");
    await api("/api/example", { method: "POST", body });
    assert.equal(fetchMock.mock.calls[1][1].headers["Content-Type"], undefined);
    assert.equal(fetchMock.mock.calls[1][1].body, body);
    assert.equal(fetchMock.mock.calls[1][1].credentials, "same-origin");
  } finally {
    vi.unstubAllGlobals();
  }
});

test("formats FastAPI validation detail arrays without [object Object]", () => {
  const message = formatApiError([
    {
      loc: ["body", "amenities", 0, "label"],
      msg: "Value error, 未知設備：冷氣",
      type: "value_error",
    },
    {
      loc: ["body", "amenities", 1, "label"],
      msg: "Value error, 未知設備：網路",
      type: "value_error",
    },
  ]);
  assert.equal(
    message,
    "amenities.0.label：Value error, 未知設備：冷氣；amenities.1.label：Value error, 未知設備：網路"
  );
});

test("keeps string detail unchanged", () => {
  assert.equal(formatApiError("找不到房屋"), "找不到房屋");
});

test("session subscribers are notified when the cache is cleared", () => {
  let calls = 0;
  const unsubscribe = subscribeSession(() => {
    calls += 1;
  });

  clearSessionCache();
  assert.equal(calls, 1);

  unsubscribe();
  clearSessionCache();
  assert.equal(calls, 1);
});

test("non-2xx responses throw ApiError with the status", async () => {
  const fetchMock = async () =>
    new Response(JSON.stringify({ detail: "登入已失效" }), { status: 401 });
  const original = globalThis.fetch;
  globalThis.fetch = fetchMock as typeof fetch;

  try {
    await assert.rejects(api("/api/admin/auth/me"), (error: unknown) => {
      assert.ok(error instanceof ApiError);
      assert.equal(error.status, 401);
      assert.equal(error.message, "登入已失效");
      return true;
    });
  } finally {
    globalThis.fetch = original;
  }
});

test("network failures do not carry a status (backend might be down)", async () => {
  const original = globalThis.fetch;
  globalThis.fetch = (async () => {
    throw new TypeError("fetch failed");
  }) as typeof fetch;

  try {
    await assert.rejects(api("/api/health"), (error: unknown) => {
      // 網路錯誤不是 ApiError，呼叫端才不會誤判成 401。
      assert.ok(!(error instanceof ApiError));
      return true;
    });
  } finally {
    globalThis.fetch = original;
  }
});
