import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import FavoritesPage from "@/app/favorites/page";
import { rememberSearchHref } from "@/lib/search-url";
vi.mock("@/lib/use-logged-in", () => ({ useLoggedIn: () => true }));
vi.mock("@/components/MemberPage", () => ({ MemberPage: ({ children }: { children: React.ReactNode }) => <main>{children}</main> }));
vi.mock("@/lib/api", () => ({ api: vi.fn(async (path: string) => path === "/api/favorites" ? { items: [{ id: 9, title: "收藏房源" }] } : {}) }));
vi.mock("@/components/ListingCard", () => ({ ListingCard: ({ onOpenDetail }: { onOpenDetail: () => void }) => <button onClick={onOpenDetail}>收藏房源</button> }));
vi.mock("@/components/ListingDetail", () => ({ ListingDetail: ({ onBack }: { onBack: () => void }) => <button onClick={onBack}>關閉預覽</button> }));
beforeEach(() => {
  sessionStorage.clear();
  HTMLDialogElement.prototype.showModal = function () { this.setAttribute("open", ""); };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute("open"); this.dispatchEvent(new Event("close")); };
});
test("continues with the remembered search and closes preview without removing favorites", async () => {
  const href = "/search?districts=中山區&rent_max=25000&view=map";
  rememberSearchHref(href);
  render(<FavoritesPage />);
  expect(screen.getByRole("link", { name: "繼續找房 →" }).getAttribute("href")).toBe(href);
  fireEvent.click(await screen.findByRole("button", { name: "收藏房源" }));
  expect(screen.getByRole("dialog", { name: "房屋詳細資料" })).toBeTruthy();
  expect(document.body.style.overflow).toBe("hidden");
  fireEvent.click(screen.getByRole("button", { name: "關閉預覽" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(screen.getByRole("button", { name: "收藏房源" })).toBeTruthy();
  expect(document.body.style.overflow).toBe("");
});
