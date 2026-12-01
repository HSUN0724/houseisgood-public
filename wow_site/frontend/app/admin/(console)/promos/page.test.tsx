import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, test, vi } from "vitest";

vi.mock("@/lib/promos", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/promos")>();
  return {
    ...actual,
    fetchAdminPromos: vi.fn(),
    createPromo: vi.fn(),
    updatePromo: vi.fn(),
    movePromo: vi.fn(),
    deletePromo: vi.fn(),
  };
});

import {
  createPromo,
  deletePromo,
  fetchAdminPromos,
  movePromo,
  promoStatus,
  updatePromo,
  type PromoAdminSlide,
} from "@/lib/promos";
import AdminPromosPage from "./page";

const load = vi.mocked(fetchAdminPromos);
const create = vi.mocked(createPromo);
const update = vi.mocked(updatePromo);
const move = vi.mocked(movePromo);
const remove = vi.mocked(deletePromo);

function slide(overrides: Partial<PromoAdminSlide> = {}): PromoAdminSlide {
  return {
    id: 1,
    title: "房東免費刊登",
    image_url: "http://s3/promo/1.png",
    description: null,
    link_url: "/landlord",
    sort_order: 0,
    enabled: true,
    starts_at: null,
    ends_at: null,
    created_at: "2026-11-05T00:00:00Z",
    updated_at: "2026-11-05T00:00:00Z",
    ...overrides,
  };
}

describe("搜尋頁輪播管理頁", () => {
  beforeEach(() => {
    for (const mock of [load, create, update, move, remove]) mock.mockReset();
    load.mockResolvedValue([slide(), slide({ id: 2, title: "AI 助手", sort_order: 1, enabled: false })]);
  });

  test("列出輪播圖與狀態", async () => {
    render(<AdminPromosPage />);

    expect(await screen.findByText("房東免費刊登")).toBeTruthy();
    expect(screen.getByText("刊登中")).toBeTruthy();
    // 「停用」也是第一列的按鈕文字，只看狀態標籤。
    expect(screen.getAllByText("停用").some((element) => element.tagName === "SPAN")).toBe(true);
    // 第一張不能再往前、最後一張不能再往後。
    expect(screen.getByRole("button", { name: "房東免費刊登 往前移" })).toHaveProperty("disabled", true);
    expect(screen.getByRole("button", { name: "AI 助手 往後移" })).toHaveProperty("disabled", true);
  });

  test("新增時送出欄位與圖片", async () => {
    const user = userEvent.setup();
    create.mockResolvedValue(slide({ id: 3 }));
    render(<AdminPromosPage />);
    await screen.findByText("房東免費刊登");

    await user.click(screen.getByRole("button", { name: "新增輪播圖" }));
    await user.type(screen.getByLabelText("新增標題"), "  雙十一活動 ");
    await user.type(screen.getByLabelText("新增連結"), "/search");
    const file = new File(["png"], "slide.png", { type: "image/png" });
    await user.upload(screen.getByLabelText("圖片"), file);
    await user.click(screen.getByRole("button", { name: "新增" }));

    await waitFor(() => expect(create).toHaveBeenCalledTimes(1));
    expect(create.mock.calls[0]).toEqual([
      {
        title: "雙十一活動",
        description: null,
        link_url: "/search",
        enabled: true,
        starts_at: null,
        ends_at: null,
      },
      file,
    ]);
  });

  test("上傳圖片時標題可以留空", async () => {
    const user = userEvent.setup();
    create.mockResolvedValue(slide({ id: 3, title: "" }));
    render(<AdminPromosPage />);
    await screen.findByText("房東免費刊登");

    await user.click(screen.getByRole("button", { name: "新增輪播圖" }));
    const file = new File(["png"], "slide.png", { type: "image/png" });
    await user.upload(screen.getByLabelText("圖片"), file);
    await user.click(screen.getByRole("button", { name: "新增" }));

    await waitFor(() => expect(create).toHaveBeenCalledTimes(1));
    expect(create.mock.calls[0][0].title).toBe("");
    expect(create.mock.calls[0][1]).toBe(file);
  });

  test("沒填標題的輪播在列表標示「未填標題」", async () => {
    load.mockResolvedValue([slide({ title: "", link_url: null })]);
    render(<AdminPromosPage />);

    expect(await screen.findByText("（未填標題）")).toBeTruthy();
    expect(screen.getByRole("button", { name: "推薦活動 往前移" })).toBeTruthy();
  });

  test("不上傳圖片時，只填外部網址也能新增", async () => {
    const user = userEvent.setup();
    create.mockResolvedValue(slide({ id: 3, image_url: null }));
    render(<AdminPromosPage />);
    await screen.findByText("房東免費刊登");

    await user.click(screen.getByRole("button", { name: "新增輪播圖" }));
    await user.type(screen.getByLabelText("新增連結"), "https://partner.example/sale");
    await user.click(screen.getByRole("button", { name: "新增" }));

    await waitFor(() => expect(create).toHaveBeenCalledTimes(1));
    expect(create.mock.calls[0]).toEqual([
      {
        title: "",
        description: null,
        link_url: "https://partner.example/sale",
        enabled: true,
        starts_at: null,
        ends_at: null,
      },
      null,
    ]);
    expect(await screen.findByText(/已抓取網址預覽/)).toBeTruthy();
  });

  test("沒有圖片也沒有外部網址時不送出", async () => {
    const user = userEvent.setup();
    render(<AdminPromosPage />);
    await screen.findByText("房東免費刊登");

    await user.click(screen.getByRole("button", { name: "新增輪播圖" }));
    await user.type(screen.getByLabelText("新增連結"), "/landlord");
    await user.click(screen.getByRole("button", { name: "新增" }));

    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(create).not.toHaveBeenCalled();
  });

  test("沒有圖的輪播在列表顯示為文字卡片", async () => {
    load.mockResolvedValue([slide({ image_url: null, description: "全館八折" })]);
    render(<AdminPromosPage />);

    expect(await screen.findByText("文字卡片")).toBeTruthy();
    expect(screen.getByText("全館八折")).toBeTruthy();
  });

  test("停用、調整順序與刪除都會呼叫 API 並重新載入", async () => {
    const user = userEvent.setup();
    update.mockResolvedValue(slide({ enabled: false }));
    move.mockResolvedValue([]);
    remove.mockResolvedValue();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<AdminPromosPage />);
    await screen.findByText("房東免費刊登");

    await user.click(screen.getAllByRole("button", { name: "停用" })[0]);
    await waitFor(() => expect(update).toHaveBeenCalledWith(1, { enabled: false }));

    await user.click(screen.getByRole("button", { name: "AI 助手 往前移" }));
    await waitFor(() => expect(move).toHaveBeenCalledWith(2, "up"));

    await user.click(screen.getAllByRole("button", { name: "刪除" })[0]);
    await waitFor(() => expect(remove).toHaveBeenCalledWith(1));
    expect(load.mock.calls.length).toBeGreaterThanOrEqual(4);
  });
});

describe("promoStatus", () => {
  const now = new Date("2026-11-05T12:00:00Z");

  test("依啟用狀態與刊登期間判斷", () => {
    expect(promoStatus({ enabled: false, starts_at: null, ends_at: null }, now)).toBe("停用");
    expect(promoStatus({ enabled: true, starts_at: "2026-11-06T00:00:00Z", ends_at: null }, now)).toBe("尚未開始");
    expect(promoStatus({ enabled: true, starts_at: null, ends_at: "2026-11-05T12:00:00Z" }, now)).toBe("已結束");
    expect(promoStatus({ enabled: true, starts_at: null, ends_at: null }, now)).toBe("刊登中");
  });
});
