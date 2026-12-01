import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AssistantPage from "@/app/assistant/page";
import { compareItem } from "./__fixtures__/system-compare";

const { apiMock, streamMock, useSearchCriteriaMock } = vi.hoisted(() => ({
  apiMock: vi.fn(),
  streamMock: vi.fn(),
  useSearchCriteriaMock: vi.fn(),
}));
const scrollToMock = vi.fn();
vi.mock("@/lib/api", () => ({ api: apiMock, apiStream: streamMock }));
vi.mock("@/lib/use-logged-in", () => ({ useLoggedIn: () => true }));
vi.mock("@/components/SearchProvider", () => ({
  useSearchCriteria: useSearchCriteriaMock,
}));
vi.mock("@/components/ListingDetailDialog", () => ({
  ListingDetailDialog: ({ id }: { id: number | null }) =>
    id === null ? null : <div role="dialog" aria-label="房屋詳細資料">{`詳情 ${id}`}</div>,
}));

function sendMessage() {
  fireEvent.change(screen.getByLabelText("輸入租屋問題"), { target: { value: "我想找有電梯的套房" } });
  fireEvent.click(screen.getByRole("button", { name: "送出" }));
}

function reply(onEvent: (event: unknown) => void) {
  onEvent({
    type: "result", conversation_id: 12, title: "套房搜尋",
    messages: [
      { role: "user", content: "我想找有電梯的套房" },
      { role: "assistant", content: "我可以幫你找。請問預算大約多少？" },
    ],
  });
}

describe("AssistantPage cat interaction", () => {
  beforeEach(() => {
    apiMock.mockReset();
    apiMock.mockResolvedValue({ items: [] });
    streamMock.mockReset();
    useSearchCriteriaMock.mockReturnValue(null);
    Element.prototype.scrollIntoView = vi.fn();
    scrollToMock.mockReset();
    Object.defineProperty(window, "scrollTo", {
      configurable: true,
      value: scrollToMock,
    });
  });

  it("shows the focused WOW cat again after starting a new conversation", async () => {
    streamMock.mockImplementation(async (_path, _init, onEvent) => {
      reply(onEvent);
    });

    render(<AssistantPage />);
    sendMessage();
    await screen.findByText("我可以幫你找。請問預算大約多少？");
    expect(screen.queryByRole("img", { name: "坐在軟墊上專心聆聽的 WOW 貓" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /新對話/ }));

    const focusedCat = screen.getByRole("img", { name: "坐在軟墊上專心聆聽的 WOW 貓" });
    expect(focusedCat.getAttribute("src")).toBe("/assistant/cat-focused.webp");
  });

  it("shows cat tips, a thinking avatar, and both message avatars", async () => {
    let finish: () => void = () => {};
    streamMock.mockImplementation(async (_path, _init, onEvent) => {
      await new Promise<void>((resolve) => { finish = resolve; });
      reply(onEvent);
    });
    render(<AssistantPage />);
    fireEvent.click(screen.getByRole("button", { name: "點一下 WOW 貓，看看找房提示" }));
    expect(screen.getByText(/哪些條件對你最重要/)).toBeTruthy();
    sendMessage();
    expect(await screen.findByText("WOW 貓正在想一想")).toBeTruthy();
    expect(screen.getByRole("button", { name: "送出" }).hasAttribute("disabled")).toBe(true);
    await act(async () => finish());
    expect(await screen.findByText("我可以幫你找。請問預算大約多少？")).toBeTruthy();
    expect(screen.getByRole("img", { name: "你的頭像" })).toBeTruthy();
    expect(screen.getAllByRole("img", { name: "WOW 貓的頭像" }).length).toBe(2);
  });

  it("restores the draft and clears the thinking state when a reply fails", async () => {
    streamMock.mockRejectedValue(new Error("暫時無法連線"));
    render(<AssistantPage />);
    sendMessage();
    expect(await screen.findByRole("alert")).toHaveProperty("textContent", "暫時無法連線");
    await waitFor(() => expect(screen.queryByText("WOW 貓正在想一想")).toBeNull());
    expect(screen.getByLabelText("輸入租屋問題")).toHaveProperty("value", "我想找有電梯的套房");
  });

  it("keeps the latest user question at the top after the assistant replies", async () => {
    let resolveHistory!: (value: { items: Array<{ id: number; title: string; updated_at: string }> }) => void;
    apiMock.mockImplementation((path: string) => {
      if (path === "/api/meta") return Promise.resolve({});
      if (path === "/api/conversations") {
        return new Promise((resolve) => {
          resolveHistory = resolve;
        });
      }
      throw new Error(`Stale history request opened a conversation: ${path}`);
    });
    streamMock.mockImplementation(async (_path, _init, onEvent) => {
      reply(onEvent);
    });

    render(<AssistantPage />);
    await waitFor(() => expect(apiMock).toHaveBeenCalledWith("/api/conversations"));
    sendMessage();

    await screen.findByText("我可以幫你找。請問預算大約多少？");
    await waitFor(() => expect(scrollToMock).toHaveBeenCalled());
    expect(scrollToMock).toHaveBeenLastCalledWith(expect.objectContaining({ behavior: "auto" }));
    await act(async () => {
      resolveHistory({
        items: [{ id: 12, title: "套房搜尋", updated_at: "2026-11-05T00:00:00Z" }],
      });
    });
    expect(apiMock).not.toHaveBeenCalledWith("/api/conversations/12");
    expect(scrollToMock).toHaveBeenLastCalledWith(expect.objectContaining({ behavior: "auto" }));
  });

  it("sends the applied search criteria from the full assistant page", async () => {
    useSearchCriteriaMock.mockReturnValue({
      rent_min: null,
      rent_max: 20000,
      rental_types: [2],
      districts: ["大安區"],
      bedrooms: null,
      living_rooms: null,
      bathrooms: null,
      area_min: null,
      area_max: null,
      furniture: [],
      amenities: [{ label: "has_elevator", role: "required" }],
      renovation_tiers: [],
      page: 1,
      page_size: 18,
    });
    streamMock.mockImplementation(async (_path, _init, onEvent) => {
      reply(onEvent);
    });

    render(<AssistantPage />);
    sendMessage();

    await waitFor(() => expect(streamMock).toHaveBeenCalled());
    const init = streamMock.mock.calls[0][1];
    expect(JSON.parse(init.body)).toMatchObject({
      criteria: {
        rent_max: 20000,
        rental_types: [2],
        districts: ["大安區"],
        amenities: [{ label: "has_elevator", role: "required" }],
      },
    });
  });

  it("opens listing details from the in-chat comparison as a popup", async () => {
    streamMock.mockImplementation(async (_path, _init, onEvent) => {
      onEvent({
        type: "result", conversation_id: 13, title: "比較",
        messages: [
          { role: "user", content: "比較前兩間" },
          {
            role: "assistant",
            content: "這是兩間的比較。",
            comparison: [compareItem(1, 80), compareItem(2, 60)],
          },
        ],
      });
    });

    render(<AssistantPage />);
    sendMessage();
    await screen.findByText("這是兩間的比較。");

    fireEvent.click(screen.getAllByRole("button", { name: /的詳情$/ })[1]);

    expect(screen.getByRole("dialog", { name: "房屋詳細資料" }).textContent).toBe("詳情 2");
    // 對話還在，沒有換頁。
    expect(screen.getByText("這是兩間的比較。")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "查看詳情" })).toBeNull();
  });
});
