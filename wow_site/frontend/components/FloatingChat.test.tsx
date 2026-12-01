import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AssistantConversationProvider } from "@/components/AssistantConversationProvider";
import { FloatingChat } from "@/components/FloatingChat";

const { apiMock, apiStreamMock, useLoggedInMock, usePathnameMock, useSearchCriteriaMock } = vi.hoisted(() => ({
  apiMock: vi.fn(),
  apiStreamMock: vi.fn(),
  useLoggedInMock: vi.fn(),
  usePathnameMock: vi.fn(),
  useSearchCriteriaMock: vi.fn(),
}));
const scrollIntoViewMock = vi.fn();
const scrollToMock = vi.fn();

vi.mock("next/navigation", () => ({ usePathname: usePathnameMock }));
vi.mock("@/lib/use-logged-in", () => ({ useLoggedIn: useLoggedInMock }));
vi.mock("@/lib/api", () => ({ api: apiMock, apiStream: apiStreamMock }));
vi.mock("@/components/SearchProvider", () => ({
  useSearchCriteria: useSearchCriteriaMock,
}));
vi.mock("@/components/ListingDetailDialog", () => ({
  ListingDetailDialog: ({ id }: { id: number | null }) =>
    id === null ? null : <div role="dialog" aria-label="房屋詳情">房屋 {id}</div>,
}));

describe("FloatingChat", () => {
  beforeEach(() => {
    scrollIntoViewMock.mockReset();
    scrollToMock.mockReset();
    Object.defineProperty(HTMLElement.prototype, "scrollIntoView", {
      configurable: true,
      value: scrollIntoViewMock,
    });
    Object.defineProperty(HTMLElement.prototype, "scrollTo", {
      configurable: true,
      value: scrollToMock,
    });
    window.history.replaceState({}, "", "/favorites");
    localStorage.clear();
    usePathnameMock.mockReturnValue("/favorites");
    useLoggedInMock.mockReturnValue(true);
    useSearchCriteriaMock.mockReturnValue(null);
    apiMock.mockReset();
    apiMock.mockResolvedValue({ items: [] });
    apiStreamMock.mockReset();
  });

  it("opens and closes the chat panel", () => {
    render(<FloatingChat />);

    fireEvent.click(screen.getByRole("button", { name: "開啟 AI 租屋助手" }));
    expect(screen.getByRole("dialog", { name: "AI 租屋助手" })).toBeTruthy();

    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "AI 租屋助手" })).toBeNull();
  });

  it("opens the chat and focuses the input from the helper prompt", async () => {
    render(<FloatingChat />);

    const prompt = screen.getByRole("button", { name: "開啟 AI 小助手並輸入租屋需求" });
    expect(prompt.textContent).toContain("可以直接點擊我，並輸入租屋相關需求或偏好喔！");
    expect(prompt.className).toContain("w-fit");
    expect(prompt.className).not.toContain("w-64");

    fireEvent.click(prompt);

    expect(screen.getByRole("dialog")).toBeTruthy();
    await waitFor(() => expect(document.activeElement).toBe(document.getElementById("floating-chat-input")));
  });

  it("hides the signed-in helper prompt after the chat is opened", async () => {
    const { unmount } = render(<FloatingChat />);

    fireEvent.click(screen.getByRole("button", { name: "開啟 AI 租屋助手" }));
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() =>
      expect(
        screen.queryByRole("button", { name: "開啟 AI 小助手並輸入租屋需求" })
      ).toBeNull()
    );

    unmount();
    render(<FloatingChat />);
    await waitFor(() =>
      expect(
        screen.queryByRole("button", { name: "開啟 AI 小助手並輸入租屋需求" })
      ).toBeNull()
    );
  });

  it("hides the signed-in helper prompt after the bubble is clicked", async () => {
    render(<FloatingChat />);

    fireEvent.click(screen.getByRole("button", { name: "開啟 AI 小助手並輸入租屋需求" }));
    fireEvent.keyDown(window, { key: "Escape" });

    await waitFor(() =>
      expect(
        screen.queryByRole("button", { name: "開啟 AI 小助手並輸入租屋需求" })
      ).toBeNull()
    );
  });

  it("keeps the sign-in prompt for signed-out visitors after the chat is opened", () => {
    usePathnameMock.mockReturnValue("/");
    useLoggedInMock.mockReturnValue(false);
    render(<FloatingChat />);

    fireEvent.click(screen.getByRole("button", { name: "開啟 AI 小助手並輸入租屋需求" }));
    fireEvent.keyDown(window, { key: "Escape" });

    expect(screen.getByText("登入後，即可開始與我對話喔!")).toBeTruthy();
    expect(localStorage.getItem("floating-assistant-prompt-dismissed")).toBeNull();
  });

  it("uses the same visible surface styling for the prompt and floating cat", () => {
    render(<FloatingChat />);

    const trigger = screen.getByRole("button", { name: "開啟 AI 租屋助手" });
    const prompt = screen.getByRole("button", { name: "開啟 AI 小助手並輸入租屋需求" });
    for (const className of ["border-emerald-200", "bg-white", "dark:border-emerald-400/80", "dark:bg-night-card", "dark:ring-2", "dark:ring-emerald-400/20"]) {
      expect(trigger.className).toContain(className);
      expect(prompt.className).toContain(className);
    }
  });

  it.each(["/login", "/register", "/forgot-password", "/reset-password"])(
    "does not render on the account page %s, even when signed in",
    (path) => {
      usePathnameMock.mockReturnValue(path);
      for (const loggedIn of [false, true]) {
        useLoggedInMock.mockReturnValue(loggedIn);
        const { container, unmount } = render(<FloatingChat />);
        expect(container.innerHTML).toBe("");
        unmount();
      }
    }
  );

  it("shows to signed-out visitors only on the home and search pages", () => {
    useLoggedInMock.mockReturnValue(false);
    for (const path of ["/favorites", "/compare", "/landlord", "/listing/12"]) {
      usePathnameMock.mockReturnValue(path);
      const { container, unmount } = render(<FloatingChat />);
      expect(container.innerHTML).toBe("");
      unmount();
    }

    for (const path of ["/", "/search"]) {
      usePathnameMock.mockReturnValue(path);
      const { unmount } = render(<FloatingChat />);
      expect(screen.getByRole("button", { name: "開啟 AI 租屋助手" })).toBeTruthy();
      expect(screen.getByText("登入後，即可開始與我對話喔!")).toBeTruthy();
      unmount();
    }
  });

  it("shows on every regular page once signed in", () => {
    useLoggedInMock.mockReturnValue(true);
    for (const path of ["/", "/search", "/favorites", "/compare", "/listing/12"]) {
      usePathnameMock.mockReturnValue(path);
      const { unmount } = render(<FloatingChat />);
      expect(screen.getByRole("button", { name: "開啟 AI 租屋助手" })).toBeTruthy();
      unmount();
    }
  });

  it("sends a message and renders the streamed reply", async () => {
    apiStreamMock.mockImplementation(async (_path, _init, onEvent) => {
      onEvent({
        type: "result",
        conversation_id: 12,
        title: "大安區套房",
        messages: [
          { role: "user", content: "找大安區套房" },
          { role: "assistant", content: "我找到適合的房屋。" },
        ],
      });
    });

    render(<FloatingChat />);
    fireEvent.click(screen.getByRole("button", { name: "開啟 AI 租屋助手" }));
    fireEvent.change(screen.getByLabelText("輸入租屋需求"), { target: { value: "找大安區套房" } });
    fireEvent.click(screen.getByRole("button", { name: "送出訊息" }));

    await waitFor(() => expect(screen.getByText("我找到適合的房屋。")).toBeTruthy());
    expect(apiStreamMock).toHaveBeenCalledWith(
      "/api/assistant/chat",
      expect.objectContaining({ method: "POST" }),
      expect.any(Function),
    );
  });

  it("keeps the latest user question at the top after the assistant replies", async () => {
    let resolveHistory!: (value: { items: Array<{ id: number; title: string; updated_at: string }> }) => void;
    apiMock.mockImplementation((path: string) => {
      if (path === "/api/conversations") {
        return new Promise((resolve) => {
          resolveHistory = resolve;
        });
      }
      throw new Error(`Stale history request opened a conversation: ${path}`);
    });
    apiStreamMock.mockImplementation(async (_path, _init, onEvent) => {
      onEvent({
        type: "result",
        conversation_id: 12,
        title: "大安區套房",
        messages: [
          { role: "user", content: "找大安區套房" },
          { role: "assistant", content: "這是一段很長的租屋建議。" },
        ],
      });
    });

    render(
      <AssistantConversationProvider>
        <FloatingChat />
      </AssistantConversationProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: "開啟 AI 租屋助手" }));
    await waitFor(() => expect(apiMock).toHaveBeenCalledWith("/api/conversations"));
    fireEvent.change(screen.getByLabelText("輸入租屋需求"), { target: { value: "找大安區套房" } });
    fireEvent.click(screen.getByRole("button", { name: "送出訊息" }));

    await waitFor(() => expect(screen.getByText("這是一段很長的租屋建議。")).toBeTruthy());
    await waitFor(() => expect(scrollToMock).toHaveBeenCalled());
    expect(scrollToMock.mock.contexts.at(-1)).toBe(screen.getByRole("log", { name: "AI 對話訊息" }));
    expect(scrollToMock).toHaveBeenLastCalledWith(expect.objectContaining({ behavior: "auto" }));
    await act(async () => {
      resolveHistory({
        items: [{ id: 12, title: "大安區套房", updated_at: "2026-11-04T00:00:00Z" }],
      });
    });
    expect(apiMock).not.toHaveBeenCalledWith("/api/conversations/12");
    expect(scrollToMock.mock.contexts.at(-1)).toBe(screen.getByRole("log", { name: "AI 對話訊息" }));
  });

  it("uses a dark background for user message bubbles", async () => {
    apiStreamMock.mockImplementation(async (_path, _init, onEvent) => {
      onEvent({
        type: "result",
        conversation_id: 12,
        title: "大安區套房",
        messages: [
          { role: "user", content: "找大安區套房" },
          { role: "assistant", content: "我找到適合的房屋。" },
        ],
      });
    });

    render(<FloatingChat />);
    fireEvent.click(screen.getByRole("button", { name: "開啟 AI 租屋助手" }));
    fireEvent.change(screen.getByLabelText("輸入租屋需求"), { target: { value: "找大安區套房" } });
    fireEvent.click(screen.getByRole("button", { name: "送出訊息" }));

    await waitFor(() => expect(screen.getByText("我找到適合的房屋。")).toBeTruthy());
    const bubble = screen.getAllByText("找大安區套房")[0].closest("div");
    expect(bubble?.className).toContain("bg-emerald-700");
    expect(bubble?.className).toContain("dark:bg-emerald-800");
    expect(
      screen
        .getByText("我找到適合的房屋。")
        .closest('[class*="dark:bg-home-night-soft"]')
    ).toBeTruthy();
  });

  it("uses the themed floating chat surfaces", () => {
    render(<FloatingChat />);
    fireEvent.click(screen.getByRole("button", { name: "開啟 AI 租屋助手" }));

    const panel = screen.getByRole("dialog", { name: "AI 租屋助手" });
    expect(panel.className).toContain("bg-cream");
    expect(panel.className).toContain("dark:bg-home-night");
    expect(
      screen
        .getByText("嗨！想找什麼樣的房屋？")
        .closest('[class*="dark:bg-home-night-soft"]')
    ).toBeTruthy();
  });

  it("loads saved conversations and lets the user switch history", async () => {
    apiMock.mockImplementation(async (path: string) => {
      if (path === "/api/conversations") {
        return {
          items: [
            { id: 21, title: "幫我找大安區的套房", updated_at: "2026-11-03T00:00:00Z" },
            { id: 20, title: "推薦有電梯的房屋", updated_at: "2026-11-02T00:00:00Z" },
          ],
        };
      }
      if (path === "/api/conversations/21") {
        return {
          id: 21,
          title: "幫我找大安區的套房",
          messages: [
            { id: 1, role: "user", content: "幫我找大安區的套房", cards: [], comparison: null, relaxations: [] },
            { id: 2, role: "assistant", content: "這是你上次的找房結果", cards: [], comparison: null, relaxations: [] },
          ],
        };
      }
      throw new Error(`Unexpected API path: ${path}`);
    });

    render(<FloatingChat />);
    fireEvent.click(screen.getByRole("button", { name: "開啟 AI 租屋助手" }));

    await waitFor(() => expect(screen.getByText("這是你上次的找房結果")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "開啟對話選單" }));

    expect(screen.getByRole("menu", { name: "對話選單" })).toBeTruthy();
    expect(screen.getByRole("menuitem", { name: "歷史詢問記錄" })).toBeTruthy();
    expect(screen.getByRole("menuitem", { name: /新對話/ })).toBeTruthy();
    fireEvent.click(screen.getByRole("menuitem", { name: "歷史詢問記錄" }));

    expect(screen.getByRole("region", { name: "對話紀錄清單" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "幫我找大安區的套房" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "推薦有電梯的房屋" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "返回目前對話" }));
    fireEvent.click(screen.getByRole("button", { name: "開啟對話選單" }));
    fireEvent.click(screen.getByRole("menuitem", { name: /新對話/ }));
    expect(screen.getByText("嗨！想找什麼樣的房屋？")).toBeTruthy();
  });

  it("sends active page filters with the chat message", async () => {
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
    apiStreamMock.mockImplementation(async (_path, _init, onEvent) => {
      onEvent({
        type: "result",
        conversation_id: 14,
        title: "目前偏好",
        messages: [
          { role: "user", content: "使用目前條件", cards: [] },
          { role: "assistant", content: "已帶入條件", cards: [] },
        ],
      });
    });

    render(<FloatingChat />);
    fireEvent.click(screen.getByRole("button", { name: "開啟 AI 租屋助手" }));
    fireEvent.change(screen.getByLabelText("輸入租屋需求"), {
      target: { value: "使用目前條件" },
    });
    fireEvent.click(screen.getByRole("button", { name: "送出訊息" }));

    await waitFor(() => expect(apiStreamMock).toHaveBeenCalled());
    const init = apiStreamMock.mock.calls[0][1];
    expect(JSON.parse(init.body)).toMatchObject({
      message: "使用目前條件",
      criteria: {
        rent_max: 20000,
        rental_types: [2],
        districts: ["大安區"],
        amenities: [{ label: "has_elevator", role: "required" }],
      },
    });
  });

  it("renders listing cards returned by the assistant", async () => {
    apiStreamMock.mockImplementation(async (_path, _init, onEvent) => {
      onEvent({
        type: "result",
        conversation_id: 13,
        title: "推薦房源",
        messages: [
          { role: "user", content: "推薦大安區房源", cards: [] },
          {
            role: "assistant",
            content: "找到一間符合條件的房源。",
            cards: [
              {
                id: 101,
                title: "大安區安靜套房",
                rent: 18000,
                kind: 2,
                rental_type: "獨立套房",
                district: "大安區",
                area_ping: 8,
                bedrooms: 1,
                living_rooms: 0,
                bathrooms: 1,
                floor: 3,
                total_floor: 5,
                mrt_distance_m: 450,
                image_url: null,
                image_count: 0,
                source_url: null,
                furniture: [],
                amenities: [],
                preferred_hits: 0,
                preferred_total: 0,
                preferred_matched: [],
                inferred: false,
              },
            ],
          },
        ],
      });
    });

    render(<FloatingChat />);
    fireEvent.click(screen.getByRole("button", { name: "開啟 AI 租屋助手" }));
    fireEvent.change(screen.getByLabelText("輸入租屋需求"), {
      target: { value: "推薦大安區房源" },
    });
    fireEvent.click(screen.getByRole("button", { name: "送出訊息" }));

    await waitFor(() => {
      expect(screen.getByRole("region", { name: "推薦房源" })).toBeTruthy();
    });
    expect(screen.getByText("大安區安靜套房")).toBeTruthy();
    expect(screen.getByText("$18,000")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "查看詳情" }));

    expect(screen.getByRole("dialog", { name: "房屋詳情" })).toHaveProperty("textContent", "房屋 101");
    expect(screen.queryByRole("link", { name: "查看詳情" })).toBeNull();
  });

  it("shows a login action for signed-out visitors", () => {
    usePathnameMock.mockReturnValue("/");
    useLoggedInMock.mockReturnValue(false);
    render(<FloatingChat />);

    expect(screen.getByText("登入後，即可開始與我對話喔!")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "開啟 AI 租屋助手" }));

    expect(screen.getByText("登入後開始聊天")).toBeTruthy();
    expect(screen.getByRole("link", { name: "前往登入" }).getAttribute("href")).toBe("/login");
  });

  it("shows the signed-in UI in local preview mode", async () => {
    window.history.replaceState({}, "", "/search?chatPreview=logged-in");
    usePathnameMock.mockReturnValue("/search");
    useLoggedInMock.mockReturnValue(false);

    render(<FloatingChat />);
    expect(screen.getByText("登入後，即可開始與我對話喔!")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "開啟 AI 租屋助手" }));

    await waitFor(() => {
      expect(screen.getByText(/本機登入預覽模式/)).toBeTruthy();
    });
    expect(screen.queryByRole("link", { name: "前往登入" })).toBeNull();
    expect(screen.getByLabelText("輸入租屋需求")).toBeTruthy();
  });

  it("does not render on the full assistant page", () => {
    usePathnameMock.mockReturnValue("/assistant");
    const { container } = render(<FloatingChat />);
    expect(container.innerHTML).toBe("");
  });

  it("stays closed after returning from the full assistant page", () => {
    const { rerender } = render(<FloatingChat />);
    fireEvent.click(screen.getByRole("button", { name: "開啟 AI 租屋助手" }));
    expect(screen.getByRole("dialog", { name: "AI 租屋助手" })).toBeTruthy();

    usePathnameMock.mockReturnValue("/assistant");
    rerender(<FloatingChat />);
    usePathnameMock.mockReturnValue("/");
    rerender(<FloatingChat />);

    expect(screen.queryByRole("dialog", { name: "AI 租屋助手" })).toBeNull();
    expect(screen.getByRole("button", { name: "開啟 AI 租屋助手" })).toBeTruthy();
  });

  describe("dragging and docking", () => {
    // jsdom 預設可視範圍 1024×768。
    function launcher() {
      return screen.getByRole("button", { name: /AI 租屋助手$/ });
    }

    function placeLauncher(left: number, bottomGap: number) {
      // jsdom 沒有版面，直接給按鈕一個位置。
      const button = launcher();
      button.getBoundingClientRect = () =>
        ({ left, bottom: window.innerHeight - bottomGap }) as DOMRect;
      return button;
    }

    function drag(element: HTMLElement, from: [number, number], to: [number, number]) {
      fireEvent.pointerDown(element, { button: 0, pointerId: 1, clientX: from[0], clientY: from[1] });
      fireEvent.pointerMove(element, { pointerId: 1, clientX: to[0], clientY: to[1] });
      fireEvent.pointerUp(element, { pointerId: 1, clientX: to[0], clientY: to[1] });
    }

    function saved() {
      return JSON.parse(localStorage.getItem("wow.floatingChat.dock") ?? "null");
    }

    afterEach(() => localStorage.clear());

    it("follows the pointer freely while dragging", () => {
      render(<FloatingChat />);
      const button = placeLauncher(900, 24);

      fireEvent.pointerDown(button, { button: 0, pointerId: 1, clientX: 930, clientY: 700 });
      fireEvent.pointerMove(button, { pointerId: 1, clientX: 530, clientY: 400 });

      expect(button.style.left).toBe("500px");
      expect(button.style.bottom).toBe("324px");
    });

    it("snaps to the left side but keeps the height where it was dropped", () => {
      render(<FloatingChat />);
      const button = placeLauncher(900, 24);

      drag(button, [930, 700], [130, 400]);
      fireEvent.click(button);

      // 水平回到 class 定位（貼左側），高度留在放開處。
      expect(button.style.left).toBe("");
      // 按鈕貼齊左邊緣，四角維持圓角。
      expect(button.className).toContain("left-0");
      expect(button.className).toContain("rounded-2xl");
      expect(button.className).not.toMatch(/rounded-[lr]-|border-[lr]-0/);
      expect(button.className).not.toContain("right-0");
      expect(button.style.bottom).toBe("324px");
      expect(saved()).toEqual({ side: "left", bottom: 324 });
      // 拖完放開的那一下 click 不算數。
      expect(screen.queryByRole("dialog", { name: "AI 租屋助手" })).toBeNull();

      // 之後正常點一下打開：對話視窗在左側、按鈕上方。
      fireEvent.click(button);
      const panel = screen.getByRole("dialog", { name: "AI 租屋助手" });
      expect(panel.className).toContain("left-4");
      expect(panel.style.bottom).toBe(`${324 + 64 + 12}px`);
    });

    it("opens the panel below the launcher when it is docked high up", () => {
      render(<FloatingChat />);
      const button = placeLauncher(900, 24);

      drag(button, [930, 700], [930, 100]);
      fireEvent.click(button);
      fireEvent.click(button);

      // 按鈕離下緣 624：頂端在 768-624-64=80，視窗開在 80+64+12。
      expect(button.className).toContain("right-0");
      expect(saved()).toEqual({ side: "right", bottom: 624 });
      expect(screen.getByRole("dialog", { name: "AI 租屋助手" }).style.top).toBe("156px");
    });

    it("still opens on the next tap after a touch drag (no click follows a touch drag)", () => {
      render(<FloatingChat />);
      const button = placeLauncher(300, 24);

      // 手指拖曳：放開後瀏覽器不會送 click。
      fireEvent.pointerDown(button, { button: 0, pointerId: 1, pointerType: "touch", clientX: 330, clientY: 700 });
      fireEvent.pointerMove(button, { pointerId: 1, pointerType: "touch", clientX: 60, clientY: 400 });
      fireEvent.pointerUp(button, { pointerId: 1, pointerType: "touch", clientX: 60, clientY: 400 });
      expect(button.className).toContain("left-0");

      // 之後的一次點擊：按下、放開、click。
      fireEvent.pointerDown(button, { button: 0, pointerId: 2, pointerType: "touch", clientX: 30, clientY: 400 });
      fireEvent.pointerUp(button, { pointerId: 2, pointerType: "touch", clientX: 30, clientY: 400 });
      fireEvent.click(button);

      expect(screen.getByRole("dialog", { name: "AI 租屋助手" })).toBeTruthy();
    });

    it("restores the saved side and height", () => {
      localStorage.setItem("wow.floatingChat.dock", JSON.stringify({ side: "left", bottom: 200 }));
      render(<FloatingChat />);

      expect(launcher().className).toContain("left-0");
      expect(launcher().style.bottom).toBe("200px");
    });

    it("treats tiny pointer movement as a click", () => {
      render(<FloatingChat />);
      const button = placeLauncher(900, 24);

      drag(button, [930, 700], [932, 701]);
      fireEvent.click(button);

      expect(localStorage.getItem("wow.floatingChat.dock")).toBeNull();
      expect(button.style.bottom).toBe("");
      expect(screen.getByRole("dialog", { name: "AI 租屋助手" })).toBeTruthy();
    });

    it("moves the hint bubble together with the launcher while dragging", () => {
      render(<FloatingChat />);
      const bubble = screen.getByRole("button", { name: "開啟 AI 小助手並輸入租屋需求" });
      const button = placeLauncher(900, 24);

      fireEvent.pointerDown(button, { button: 0, pointerId: 1, clientX: 930, clientY: 700 });
      fireEvent.pointerMove(button, { pointerId: 1, clientX: 230, clientY: 400 });

      // 按鈕拖到左半邊（left 200）、離下緣 324：泡泡改靠左、在按鈕上方，小尖角也換邊。
      expect(bubble.style.left).toBe("200px");
      expect(bubble.style.bottom).toBe(`${324 + 64 + 12}px`);
      expect(bubble.querySelector("span")!.className).toContain("left-2");

      fireEvent.pointerUp(button, { pointerId: 1, clientX: 230, clientY: 400 });

      // 放開後泡泡回到停靠側的 class，高度跟著按鈕。
      expect(bubble.style.left).toBe("");
      expect(bubble.className).toContain("left-4");
      expect(bubble.style.bottom).toBe(`${324 + 64 + 12}px`);
    });

    it("moves the open panel together with the launcher while dragging its header", () => {
      render(<FloatingChat />);
      const button = placeLauncher(900, 24);
      fireEvent.click(button);
      const panel = screen.getByRole("dialog", { name: "AI 租屋助手" });
      const header = panel.querySelector("header")!;

      fireEvent.pointerDown(header, { button: 0, pointerId: 1, clientX: 800, clientY: 700 });
      fireEvent.pointerMove(header, { pointerId: 1, clientX: 700, clientY: 500 });

      // 按鈕 left 800、右緣離右邊 1024-800-64=160；離下緣 224。
      expect(panel.style.right).toBe("160px");
      expect(panel.style.bottom).toBe(`${224 + 64 + 12}px`);
      fireEvent.pointerUp(header, { pointerId: 1, clientX: 700, clientY: 500 });
    });

    it("can be dragged by the open panel's header", () => {
      render(<FloatingChat />);
      const button = placeLauncher(900, 24);
      fireEvent.click(button);
      const panel = screen.getByRole("dialog", { name: "AI 租屋助手" });

      drag(panel.querySelector("header")!, [800, 300], [100, 250]);

      expect(panel.className).toContain("left-4");
      expect(saved()).toEqual({ side: "left", bottom: 74 });
      // 從標題列拖不會擋掉之後按鈕的點擊。
      fireEvent.click(button);
      expect(screen.queryByRole("dialog", { name: "AI 租屋助手" })).toBeNull();
    });
  });
});
