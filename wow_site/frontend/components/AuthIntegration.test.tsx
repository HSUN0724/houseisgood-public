import { render, screen, waitFor, fireEvent, act, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { createRef } from "react";
import { AuthScene, type AuthSceneHandle } from "@/components/AuthScene";

import LoginPage from "@/app/login/page";
import RegisterPage from "@/app/register/page";
import ForgotPasswordPage from "@/app/forgot-password/page";
import { api, loadSession } from "@/lib/api";

const mocks = vi.hoisted(() => ({
  push: vi.fn(),
  play: vi.fn(),
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: mocks.push }) }));
vi.mock("@/lib/api", () => ({ api: vi.fn(), loadSession: vi.fn() }));


beforeEach(() => {
  vi.clearAllMocks();
  mocks.play.mockReset().mockResolvedValue(undefined);
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(function (this: HTMLMediaElement) { return mocks.play(this.dataset.clip); });
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.mocked(api).mockResolvedValue({ success: true });
  vi.mocked(loadSession).mockResolvedValue({ id: 1, nickname: "小明", email: "test@example.com" });
  vi.stubGlobal("matchMedia", () => ({ matches: false }));
});

afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

test("頂部提供品牌首頁與四個導覽連結，登入註冊留在表單頁籤", () => {
  render(<LoginPage />);
  const nav = within(screen.getByRole("navigation", { name: "會員頁導覽" }));
  expect(nav.getByRole("link", { name: "WOW 挖屋首頁" }).getAttribute("href")).toBe("/");
  expect(nav.getByRole("img", { name: "WOW 挖屋 Logo" }).getAttribute("src"))
    .toBe("/auth-scene/assets/wow-logo-original.jpg");
  expect(document.querySelector('video[data-clip="idle"]')?.getAttribute("src"))
    .toBe("/auth-scene/assets/cat-idle-opaque-tail.mp4");
  expect(document.querySelector('video[data-clip="success"]')?.getAttribute("src"))
    .toBe("/auth-scene/assets/cat-success-opaque-tail.mp4");
  for (const name of ["找房", "比較", "收藏", "AI 小助手"]) {
    expect(nav.getByRole("link", { name })).toBeTruthy();
  }
  expect(nav.queryByRole("link", { name: "登入" })).toBeNull();
  expect(nav.queryByRole("link", { name: "註冊" })).toBeNull();
});

test.each(["media-error", "stalled", "unmount"])("成功影片 %s 時仍會結束等待", async (mode) => {
  const ref = createRef<AuthSceneHandle>();
  const view = render(<AuthScene ref={ref} mode="login"><span>登入表單</span></AuthScene>);
  await waitFor(() => expect(mocks.play).toHaveBeenCalledWith("idle"));
  vi.useFakeTimers();
  let finished = false;
  let entrance: Promise<void>;
  await act(async () => {
    entrance = ref.current!.playEntrance().then(() => { finished = true; });
  });
  expect(finished).toBe(false);
  if (mode === "media-error") {
    await act(async () => { fireEvent.error(document.querySelector('video[data-clip="success"]')!); });
  } else if (mode === "unmount") {
    view.unmount();
  } else {
    await act(async () => { await vi.advanceTimersByTimeAsync(4999); });
    expect(finished).toBe(false);
    await act(async () => { await vi.advanceTimersByTimeAsync(1); });
  }
  await entrance!;
  expect(finished).toBe(true);
});

test("成功影片首幀準備好前保留待機畫面，避免尾巴切換時消失", async () => {
  const ref = createRef<AuthSceneHandle>();
  const view = render(<AuthScene ref={ref} mode="login"><span>登入表單</span></AuthScene>);
  await waitFor(() => expect(mocks.play).toHaveBeenCalledWith("idle"));
  const success = document.querySelector<HTMLVideoElement>('video[data-clip="success"]')!;
  const before = success.className;
  let presentFrame: VideoFrameRequestCallback;
  success.requestVideoFrameCallback = vi.fn((callback) => { presentFrame = callback; return 1; });
  success.cancelVideoFrameCallback = vi.fn();
  let entrance: Promise<void>;
  await act(async () => { entrance = ref.current!.playEntrance(); });
  expect(success.className).toBe(before);
  await act(async () => { presentFrame!(0, {} as VideoFrameCallbackMetadata); });
  expect(success.className).not.toBe(before);
  view.unmount();
  await entrance!;
});

test("貓咪進門結束立即找房，不等待會員查詢或額外轉場", async () => {
  // 即使後續會員查詢尚未回覆，也不能阻擋登入完成後的頁面切換。
  vi.mocked(loadSession).mockImplementationOnce(() => new Promise(() => {}));
  const user = userEvent.setup();
  render(<LoginPage />);
  await user.type(screen.getByLabelText("Email"), "test@example.com");
  await user.type(screen.getByLabelText("密碼"), "Test12345");
  await user.click(screen.getByRole("button", { name: "登入" }));
  expect(api).toHaveBeenCalledWith("/api/login", {
    method: "POST",
    body: JSON.stringify({ email: "test@example.com", password: "Test12345", remember_me: false }),
  });
  await waitFor(() => expect(mocks.play).toHaveBeenCalledWith("success"));
  const enteringNav = within(screen.getByRole("navigation", { name: "會員頁導覽" }));
  expect(enteringNav.getByRole("img", { name: "WOW 挖屋 Logo" })).toBeTruthy();
  for (const name of ["找房", "比較", "收藏", "AI 小助手"]) {
    expect(enteringNav.queryByRole("link", { name })).toBeNull();
  }
  expect(mocks.push).not.toHaveBeenCalled();
  fireEvent.ended(document.querySelector('video[data-clip="success"]')!);
  await waitFor(() => expect(mocks.push).toHaveBeenCalledWith("/search"));
  expect(screen.queryByText(/登入成功/)).toBeNull();
});

test("帳密錯誤時保留表單與錯誤訊息，不播放成功動畫", async () => {
  vi.mocked(api).mockRejectedValueOnce(new Error("電子郵件或密碼不正確"));
  const user = userEvent.setup();
  render(<LoginPage />);
  await user.type(screen.getByLabelText("Email"), "test@example.com");
  await user.type(screen.getByLabelText("密碼"), "Wrong12345");
  await user.click(screen.getByRole("button", { name: "登入" }));
  expect(await screen.findByRole("alert")).toHaveProperty("textContent", "電子郵件或密碼不正確");
  expect(mocks.play).not.toHaveBeenCalledWith("success");
  expect(mocks.push).not.toHaveBeenCalled();
  expect(mocks.play).toHaveBeenCalledWith("error");
  fireEvent.ended(document.querySelector('video[data-clip="error"]')!);
  await waitFor(() => expect(mocks.play.mock.calls.at(-1)?.[0]).toBe("idle"));
});

test.each(["reduced-motion", "asset-failure"])("%s 時仍可成功登入，不等待動畫", async (mode) => {
  if (mode === "reduced-motion") vi.stubGlobal("matchMedia", () => ({ matches: true }));
  else mocks.play.mockRejectedValue(new Error("影片無法載入"));
  const user = userEvent.setup();
  render(<LoginPage />);
  await user.type(screen.getByLabelText("Email"), "test@example.com");
  await user.type(screen.getByLabelText("密碼"), "Test12345");
  await user.click(screen.getByRole("button", { name: "登入" }));
  await waitFor(() => expect(mocks.push).toHaveBeenCalledWith("/search"));
  if (mode === "reduced-motion") expect(mocks.play).not.toHaveBeenCalled();
});

test("寄碼尚未完成就顯示步驟 2，失敗時不提示也不退回步驟 1", async () => {
  let rejectMail!: (reason: Error) => void;
  vi.mocked(api).mockImplementationOnce(() => new Promise((_, reject) => { rejectMail = reject; }));
  const user = userEvent.setup();
  render(<RegisterPage />);
  await user.type(screen.getByLabelText("Email"), "test@example.com");
  await user.click(screen.getByRole("button", { name: "寄送驗證碼" }));
  // 不等待郵件 API 回應就能看見驗證碼欄位，但暫停重複操作。
  expect(screen.getByLabelText("驗證碼（6 位數）")).toBeTruthy();
  expect(screen.queryByText("處理中…")).toBeNull();
  expect(screen.getByRole("button", { name: "驗證" }).hasAttribute("disabled")).toBe(true);
  await act(async () => { rejectMail(new Error("寄送失敗，請重試")); });
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.queryByRole("button", { name: "寄送驗證碼" })).toBeNull();
  expect(screen.getByLabelText("驗證碼（6 位數）")).toBeTruthy();
  expect(screen.getByRole("button", { name: "重新寄送" }).hasAttribute("disabled")).toBe(false);
  // 失敗後仍可在步驟 2 重寄，不會卡住或退回 Email 表單。
  await user.click(screen.getByRole("button", { name: "重新寄送" }));
  expect(api).toHaveBeenCalledTimes(2);
  expect(screen.queryByRole("alert")).toBeNull();
});

test("註冊不顯示身分選項，依序寄碼、核碼並建立預設帳號", async () => {
  const user = userEvent.setup();
  render(<RegisterPage />);
  expect(screen.queryByRole("radio")).toBeNull();
  expect(screen.queryByText("選擇帳號身分")).toBeNull();
  expect(screen.queryByText("註冊房東帳號")).toBeNull();
  expect(screen.queryByText("註冊房客帳號")).toBeNull();
  await user.type(screen.getByLabelText("Email"), "test@example.com");
  await user.click(screen.getByRole("button", { name: "寄送驗證碼" }));
  expect(api).toHaveBeenNthCalledWith(1, "/api/register/send-code", {
    method: "POST", body: JSON.stringify({ email: "test@example.com" }),
  });
  await user.type(await screen.findByLabelText("驗證碼（6 位數）"), "087654");
  await user.click(screen.getByRole("button", { name: "驗證" }));
  expect(api).toHaveBeenNthCalledWith(2, "/api/register/verify-code", {
    method: "POST", body: JSON.stringify({ email: "test@example.com", code: "087654" }),
  });
  await user.type(await screen.findByLabelText("暱稱"), "小明");
  await user.type(screen.getByLabelText("密碼", { exact: true }), "Test12345");
  await user.type(screen.getByLabelText("確認密碼"), "Test12345");
  await user.click(screen.getByRole("checkbox"));
  await user.click(screen.getByRole("button", { name: "建立帳號" }));
  expect(api).toHaveBeenNthCalledWith(3, "/api/register", {
    method: "POST",
    body: JSON.stringify({ nickname: "小明", email: "test@example.com", password: "Test12345", confirm_password: "Test12345", agree_terms: true }),
  });
  expect(await screen.findByText("註冊完成")).toBeTruthy();
  expect(mocks.play).not.toHaveBeenCalledWith("success");
});

test("忘記密碼呼叫寄信 API，不直接展示假重設表單", async () => {
  vi.mocked(api).mockResolvedValueOnce({ message: "若此電子郵件存在，我們已寄出重設連結" });
  const user = userEvent.setup();
  render(<ForgotPasswordPage />);
  await user.type(screen.getByLabelText("Email"), "test@example.com");
  await user.click(screen.getByRole("button", { name: "寄送重設連結" }));
  expect(api).toHaveBeenCalledWith("/api/forgot-password", {
    method: "POST", body: JSON.stringify({ email: "test@example.com" }),
  });
  expect(await screen.findByText("若此電子郵件存在，我們已寄出重設連結")).toBeTruthy();
  expect(screen.queryByLabelText("新密碼")).toBeNull();
});

test("手機先平順放大場景，再播放開門影片", async () => {
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("max-width") }));
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockReturnValue({left:0,top:0,width:600,height:340} as DOMRect);
  let completeCamera!: () => void;
  const finished = new Promise<void>((resolve) => { completeCamera = resolve; });
  const animate = vi.fn((_frames: Keyframe[], _options: KeyframeAnimationOptions) => ({finished, cancel: vi.fn()}));
  const previous = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "animate");
  Object.defineProperty(HTMLElement.prototype, "animate", {configurable:true, value:animate});
  const ref = createRef<AuthSceneHandle>();
  const view = render(<AuthScene ref={ref} mode="login"><span>登入表單</span></AuthScene>);
  try {
    await waitFor(() => expect(mocks.play).toHaveBeenCalledWith("idle"));
    let entrance!: Promise<void>;
    await act(async () => { entrance = ref.current!.playEntrance(); });
    expect(animate).toHaveBeenCalledTimes(7);
    expect(animate.mock.calls[0]).toEqual([
      [{transformOrigin:"0 0",transform:"translate(0px, 0px) scale(1, 1)"},{transformOrigin:"0 0",transform:"none"}],
      {duration:1400,easing:"cubic-bezier(.4,0,.2,1)"},
    ]);
    expect(mocks.play).not.toHaveBeenCalledWith("success");
    await act(async () => { completeCamera(); });
    await waitFor(() => expect(mocks.play).toHaveBeenCalledWith("success"));
    view.unmount();
    await entrance;
  } finally {
    view.unmount();
    if (previous) Object.defineProperty(HTMLElement.prototype, "animate", previous);
    else Reflect.deleteProperty(HTMLElement.prototype, "animate");
  }
});
