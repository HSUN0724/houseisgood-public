import { render, screen } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { Nav } from "@/components/Nav";
import { rememberSearchHref } from "@/lib/search-url";

const session = vi.hoisted(() => ({
  user: null as { id: number; nickname: string; email: string } | null,
}));
vi.mock("next/navigation", () => ({ usePathname: () => "/search" }));
vi.mock("@/lib/api", () => ({
  api: vi.fn(), clearSessionCache: vi.fn(), loadSession: vi.fn(),
  getCachedUser: () => session.user,
  subscribeSession: () => () => {},
}));

beforeEach(() => {
  session.user = null;
  sessionStorage.clear();
});

test("搜尋連結沿用上次的搜尋條件", async () => {
  const href = "/search?districts=大安區&rent_max=25000&view=map";
  rememberSearchHref(href);
  render(<Nav />);
  expect(
    (await screen.findByRole("link", { name: "搜尋" })).getAttribute("href")
  ).toBe(href);
});

test("登入後右上角顯示暱稱，不顯示電子郵件", () => {
  session.user = { id: 1, nickname: "小明房東", email: "owner@example.com" };
  render(<Nav />);
  expect(screen.getByText("小明房東")).toBeTruthy();
  expect(screen.queryByText("owner@example.com")).toBeNull();
  expect(screen.getByRole("button", { name: "登出" })).toBeTruthy();
});

test("未登入仍顯示登入及註冊入口", () => {
  render(<Nav />);
  expect(screen.getByRole("link", { name: "登入" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "註冊" })).toBeTruthy();
});
