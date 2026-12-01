import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import LandlordPage from "@/app/landlord/page";
import { StrictMode } from "react";

const { apiMock, login } = vi.hoisted(() => ({ apiMock: vi.fn(), login: { value: true } }));
vi.mock("@/lib/api", () => ({ api: apiMock, NETWORK_ERROR: "無法連線到後端，請確認 API 已啟動且網路可達" }));
vi.mock("@/lib/use-logged-in", () => ({ useLoggedIn: () => login.value }));
beforeEach(() => {
  window.scrollTo = vi.fn();
  HTMLDialogElement.prototype.showModal = function () {
    // 保守模擬瀏覽器的非法狀態，避免替身默默接受重複開啟。
    if (!this.isConnected || this.open) throw new DOMException("Invalid dialog state", "InvalidStateError");
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () { this.removeAttribute("open"); };
});

const config = { enabled: false, max_images: 20, max_image_bytes: 5 * 1024 * 1024, max_total_bytes: 30 * 1024 * 1024, image_types: ["image/jpeg", "image/png", "image/webp"] };

function reviewFixture(overrides: Record<string, unknown> = {}) {
  return { house_id: 100, analysis_status: "pending", analysis_enabled: false, analysis_run_id: null,
    options: ["冰箱", "冷氣", "浴缸"], listing_facilities: ["冰箱"], detected_facilities: [],
    confirmed_facilities: null, review_status: "unconfirmed", snapshot: "a".repeat(64), images: [], message: null,
    ...overrides };
}

async function answer(accept = true) {
  const modal = screen.getByRole("dialog", { name: "請確認" });
  await act(async () => { fireEvent.click(within(modal).getByRole("button", { name: accept ? "確認" : "取消" })); });
}

function choose(files: File[]) {
  fireEvent.change(screen.getByLabelText("選擇房源照片"), { target: { files } });
}

function completeForm() {
  const values = { 房源標題: "測試房源", "路／街": "測試路", 號: "1", 出租樓層: "2", 建築總樓層: "5", 坪數: "8", "月租金（元）": "15000", 房源特色: "僅供替身測試", "聯絡人姓名／稱呼": "測試聯絡人", 聯絡電話: "0912-345-678" };
  fireEvent.click(within(screen.getByRole("region", { name: "租金資訊" })).getByRole("checkbox", { name: "無" }));
  Object.entries(values).forEach(([label, value]) => fireEvent.change(screen.getByLabelText(label), { target: { value } }));
}

describe("LandlordPage（所有 API 均為替身）", () => {
  beforeEach(() => {
    login.value = true;
    apiMock.mockReset();
    apiMock.mockImplementation(async (path) => path.endsWith("/config") ? config : { items: [] });
    let index = 0;
    URL.createObjectURL = vi.fn(() => `blob:preview-${index++}`);
    URL.revokeObjectURL = vi.fn();
  });

  it("keeps submission disabled and never calls write APIs before environment approval", async () => {
    render(<LandlordPage />);
    expect(await screen.findByText(/目前尚未開放儲存/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "儲存房源" })).toHaveProperty("disabled", true);
    completeForm();
    choose([new File(["preview"], "photo.png", { type: "image/png" })]);
    fireEvent.submit(screen.getByRole("form", { name: "房源刊登表單" }));
    expect(await screen.findByRole("alert")).toHaveProperty("textContent", "目前尚未開放儲存，未送出任何房源或圖片。");
    expect(apiMock.mock.calls.every(([, init]) => !init?.method)).toBe(true);
    expect(apiMock.mock.calls.map(([path]) => path)).toEqual(["/api/landlord/config"]);
  });

  it("previews photos, changes cover, removes photos and releases preview URLs", () => {
    const { unmount } = render(<LandlordPage />);
    choose([new File(["one"], "one.png", { type: "image/png" }), new File(["two"], "two.jpg", { type: "image/jpeg" })]);
    expect(screen.getAllByRole("img", { name: /^房源照片/ })).toHaveLength(2);
    expect(screen.getByAltText("房源照片 1").getAttribute("src")).toBe("blob:preview-0");
    fireEvent.click(screen.getByRole("button", { name: "設為封面照片 2" }));
    expect(screen.getByAltText("房源照片 1").getAttribute("src")).toBe("blob:preview-1");
    fireEvent.click(screen.getByRole("button", { name: "移除照片 1" }));
    expect(screen.getAllByRole("img", { name: /^房源照片/ })).toHaveLength(1);
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:preview-1");
    unmount();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:preview-0");
  });

  it("links to all eight sections and keeps card choices accessible and independent", () => {
    render(<LandlordPage />);
    const navigation = screen.getByRole("navigation", { name: "刊登表單區塊" });
    const names = ["基本資料", "租金資訊", "房東聯絡資料", "設備與家具", "租屋條件", "生活機能", "房源描述", "房源照片"];
    expect(within(navigation).getAllByRole("link")).toHaveLength(8);
    for (const name of names) {
      const link = within(navigation).getByRole("link", { name: new RegExp(name) });
      expect(link.getAttribute("href")).toBe(`#${screen.getByRole("region", { name }).id}`);
    }
    expect(screen.getAllByRole("radio")).toHaveLength(4);
    fireEvent.click(screen.getByRole("radio", { name: "整層住家" }));
    expect(screen.getByRole("radio", { name: "整層住家" })).toHaveProperty("checked", true);
    expect(screen.getByRole("radio", { name: "獨立套房" })).toHaveProperty("checked", false);
    for (const [group, names] of [["交通", ["捷運", "公車", "火車站"]], ["購物採買", ["超商", "超市", "傳統市場"]], ["周邊設施", ["學校", "公園", "醫院"]]] as const) {
      const choices = within(screen.getByRole("group", { name: group }));
      expect(choices.getAllByRole("checkbox")).toHaveLength(3);
      for (const name of names) expect(choices.getByRole("checkbox", { name })).toBeTruthy();
    }
    for (const name of ["捷運", "公車", "洗衣機", "床", "可養寵物"]) {
      fireEvent.click(screen.getByRole("checkbox", { name }));
      expect(screen.getByRole("checkbox", { name })).toHaveProperty("checked", true);
    }
    fireEvent.click(screen.getByRole("checkbox", { name: "捷運" }));
    expect(screen.getByRole("checkbox", { name: "捷運" })).toHaveProperty("checked", false);
    expect(screen.getByRole("checkbox", { name: "公車" })).toHaveProperty("checked", true);
    expect(apiMock.mock.calls.every(([, init]) => !init?.method)).toBe(true);
  });

  it("rejects unsupported formats, oversized files and excessive photo counts", () => {
    render(<LandlordPage />);
    choose([new File(["<svg/>"], "x.svg", { type: "image/svg+xml" })]);
    expect(screen.getByRole("alert").textContent).toContain("JPEG、PNG、WebP");
    choose([new File([new Uint8Array(config.max_image_bytes + 1)], "large.png", { type: "image/png" })]);
    expect(screen.getByRole("alert").textContent).toContain("5 MB");
    choose(Array.from({ length: 21 }, () => new File(["x"], "x.png", { type: "image/png" })));
    expect(screen.getByRole("alert").textContent).toContain("最多只能上傳 20 張");
    expect(screen.queryAllByRole("img")).toHaveLength(0);
  });

  it("computes progress from actual values and follows section clicks and scrolling", () => {
    render(<LandlordPage />);
    const progress = screen.getByRole("progressbar", { name: "填寫進度" });
    expect(progress.getAttribute("aria-valuenow")).toBe("0");
    completeForm();
    expect(progress.getAttribute("aria-valuenow")).toBe("4");
    choose([new File(["preview"], "photo.png", { type: "image/png" })]);
    fireEvent.click(screen.getByRole("checkbox", { name: "冰箱" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "可養寵物" }));
    expect(progress.getAttribute("aria-valuenow")).toBe("7");
    fireEvent.click(screen.getByRole("button", { name: "新增交通站點" }));
    expect(progress.getAttribute("aria-valuenow")).toBe("7");
    fireEvent.change(screen.getByLabelText("站名 1"), { target: { value: "大安站" } });
    expect(progress.getAttribute("aria-valuenow")).toBe("8");
    fireEvent.click(screen.getByRole("button", { name: "移除照片 1" }));
    expect(progress.getAttribute("aria-valuenow")).toBe("7");
    const navigation = screen.getByRole("navigation", { name: "刊登表單區塊" });
    const livingLink = within(navigation).getByRole("link", { name: /生活機能/ });
    fireEvent.click(livingLink);
    expect(livingLink.getAttribute("aria-current")).toBe("location");
    const rent = screen.getByRole("region", { name: "租金資訊" });
    const rect = vi.spyOn(rent, "getBoundingClientRect").mockReturnValue({ ...rent.getBoundingClientRect(), top: 250, height: 500 } as DOMRect);
    try {
      fireEvent.scroll(window);
      expect(within(navigation).getByRole("link", { name: /租金資訊/ }).getAttribute("aria-current")).toBe("location");
    } finally { rect.mockRestore(); }
    expect(within(navigation).getAllByRole("link")).toHaveLength(8);
    expect(screen.getAllByText("準備好了嗎？")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "儲存房源" })).toHaveProperty("disabled", true);
  });

  it("adds different transit types, removes individual stops, validates names and includes them in the payload", async () => {
    apiMock.mockImplementation(async (path, init) => {
      if (path.endsWith("/config")) return { ...config, enabled: true };
      if (!init?.method) return { items: [] };
      throw new Error("僅檢查替身 payload");
    });
    render(<LandlordPage />);
    await waitFor(() => expect(screen.getByRole("button", { name: "儲存房源" })).toHaveProperty("disabled", false));
    completeForm();
    choose([new File(["preview"], "photo.png", { type: "image/png" })]);
    const add = screen.getByRole("button", { name: "新增交通站點" });
    fireEvent.click(add);
    fireEvent.submit(screen.getByRole("form", { name: "房源刊登表單" }));
    expect(screen.getByText("請填寫每筆交通站名，或移除不需要的站點。")).toBeTruthy();
    expect(apiMock.mock.calls.every(([, init]) => !init?.method)).toBe(true);
    fireEvent.click(add); fireEvent.click(add);
    for (const [index, type, name] of [[1, "mrt", "大安站"], [2, "bus", "信義路四段站"], [3, "train", "台北車站"]] as const) {
      fireEvent.change(screen.getByLabelText(`交通類型 ${index}`), { target: { value: type } });
      fireEvent.change(screen.getByLabelText(`站名 ${index}`), { target: { value: name } });
    }
    fireEvent.click(screen.getByRole("button", { name: "刪除交通站點 2" }));
    expect(screen.getByLabelText("站名 2")).toHaveProperty("value", "台北車站");
    expect(screen.getByLabelText("交通類型 2")).toHaveProperty("value", "train");
    fireEvent.submit(screen.getByRole("form", { name: "房源刊登表單" }));
    await screen.findByText("僅檢查替身 payload");
    const [, options] = apiMock.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(JSON.parse((options.body as FormData).get("payload") as string).nearby_transit).toEqual([
      { type: "mrt", station_name: "大安站" }, { type: "train", station_name: "台北車站" },
    ]);
  });

  it("requires a photo and serializes cover order into multipart only with a mocked enabled environment", async () => {
    apiMock.mockImplementation(async (path, init) => {
      if (path.endsWith("/config")) return { ...config, enabled: true };
      if (!init?.method) return { items: [] };
      throw new Error("替身測試失敗，未連線外部服務");
    });
    render(<LandlordPage />);
    await waitFor(() => expect(screen.getByRole("button", { name: "儲存房源" })).toHaveProperty("disabled", false));
    completeForm();
    fireEvent.submit(screen.getByRole("form", { name: "房源刊登表單" }));
    expect(await screen.findByText("至少選擇一張照片才能提交。")).toBeTruthy();
    choose([new File(["one"], "one.png", { type: "image/png" }), new File(["two"], "two.jpg", { type: "image/jpeg" })]);
    fireEvent.click(screen.getByRole("button", { name: "設為封面照片 2" }));
    fireEvent.change(screen.getByLabelText("聯絡身分"), { target: { value: "agent" } });
    fireEvent.change(screen.getByLabelText("可聯絡時間（選填）"), { target: { value: "平日晚上" } });
    fireEvent.click(screen.getByLabelText("公車"));
    fireEvent.click(screen.getByLabelText("學校"));
    fireEvent.change(screen.getByLabelText("生活機能補充說明（選填）"), { target: { value: "房東自填說明" } });
    fireEvent.submit(screen.getByRole("form", { name: "房源刊登表單" }));
    await screen.findByText("替身測試失敗，未連線外部服務");
    const [, options] = apiMock.mock.calls.find(([, init]) => init?.method === "POST")!;
    const body = options.body as FormData;
    const payload = JSON.parse(body.get("payload") as string);
    expect(payload.image_order).toEqual(["new:0", "new:1"]);
    expect(payload.rent).toBe(15000);
    expect(payload.contact_name).toBe("測試聯絡人");
    expect(payload.contact_phone).toBe("0912-345-678");
    expect(payload.contact_role).toBe("agent");
    expect(payload.contact_hours).toBe("平日晚上");
    expect(payload.living_amenities).toEqual(["bus", "school"]);
    expect(payload.living_notes).toBe("房東自填說明");
    expect(payload.owner_user_id).toBeUndefined();
    expect((body.getAll("files")[0] as File).name).toBe("two.jpg");
    expect(screen.queryByText(/資料與照片已儲存/)).toBeNull();
  });

  it("uses existing login flow", async () => {
    login.value = false;
    render(<LandlordPage />);
    expect(screen.getByText("請先登入")).toBeTruthy();
    expect(screen.getByRole("link", { name: "登入" }).getAttribute("href")).toBe("/login");
    expect(screen.queryByRole("form")).toBeNull();
    await waitFor(() => expect(apiMock).toHaveBeenCalledTimes(1));
  });

  it("marks required contact fields, exposes all nine self-reported amenities, and blocks invalid phones", async () => {
    apiMock.mockImplementation(async (path) => path.endsWith("/config") ? { ...config, enabled: true } : { items: [] });
    render(<LandlordPage />);
    await waitFor(() => expect(screen.getByRole("button", { name: "儲存房源" })).toHaveProperty("disabled", false));
    expect(screen.getByLabelText("聯絡人姓名／稱呼")).toHaveProperty("required", true);
    expect(screen.getByLabelText("聯絡電話")).toHaveProperty("required", true);
    expect(screen.getByLabelText("可聯絡時間（選填）")).toHaveProperty("required", false);
    expect(screen.getByText("以下資訊由房東自行填寫，尚未經系統驗證。")).toBeTruthy();
    for (const name of ["捷運", "公車", "火車站", "超商", "超市", "傳統市場", "學校", "公園", "醫院"]) {
      expect(screen.getByRole("checkbox", { name })).toBeTruthy();
    }
    completeForm();
    choose([new File(["preview"], "photo.png", { type: "image/png" })]);
    fireEvent.change(screen.getByLabelText("聯絡電話"), { target: { value: "12345678" } });
    fireEvent.submit(screen.getByRole("form", { name: "房源刊登表單" }));
    expect(await screen.findByText(/請輸入有效的台灣手機或市話/)).toBeTruthy();
    expect(apiMock.mock.calls.every(([, init]) => !init?.method)).toBe(true);
  });

  it.each([
    { address: "測試路1號", expectedAddress: "測試路1號" },
    { address: "臺北市大安區測試路1號", expectedAddress: "測試路1號" },
    { address: "特殊地址原文不可遺失", expectedAddress: "特殊地址原文不可遺失" },
  ])("loads one's listing and preserves the address ($address)", async ({ address, expectedAddress }) => {
    const listing = {
      house_id: 100, status: "unpublished", analysis_status: "pending",
      updated_at: "2026-11-02T01:00:00Z",
      form: {
        request_key: "598658bd-79af-4a94-a700-d60586ec072f", title: "自己的房源", kind: 2,
        district: "大安區", address, floor: 2, total_floor: 5, area_ping: 8,
        bedrooms: 1, living_rooms: 0, bathrooms: 1, balcony_count: 0, has_elevator: false,
        rent: 15000, deposit: 30000, management_fee: 0, rental_period_months: 12,
        facilities: ["table"], cooking_allowed: false, pet_allowed: false, rental_subsidy: true,
        description: "替身房源", additional_notes: "", image_order: ["existing:0", "existing:1"],
        contact_name: "測試聯絡人", contact_phone: "0912345678", contact_role: "agent", contact_hours: "平日晚上",
        living_amenities: ["mrt", "park"], living_notes: "自填生活資訊",
        nearby_transit: [{ type: "bus", station_name: "原有站點" }],
      },
      images: [{ sort_order: 0, url: "https://storage.invalid/one.png" }, { sort_order: 1, url: "https://storage.invalid/two.png" }],
    };
    apiMock.mockImplementation(async (path, init) => {
      if (path.endsWith("/config")) return { ...config, enabled: true };
      if (path.endsWith("/equipment-review")) return reviewFixture();
      if (path.endsWith("/publish")) return { ...listing, status: "published" };
      if (path.endsWith("/withdraw")) return { ...listing, status: "withdrawn" };
      if (init?.method === "PUT") return { ...listing, form: { ...listing.form, title: "已編輯" } };
      if (path.endsWith("/100")) return listing;
      return { items: [listing] };
    });
    render(<LandlordPage />);
    await screen.findByText("自己的房源");
    fireEvent.click(screen.getByRole("button", { name: "編輯房源" }));
    await screen.findByRole("heading", { name: "編輯房源" });
    expect(screen.getByLabelText("房源標題")).toHaveProperty("value", "自己的房源");
    expect(screen.getByText(`完整地址：臺北市大安區${expectedAddress}`)).toBeTruthy();
    expect(screen.queryByRole("heading", { name: /^我的房源/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /^確認設備/ })).toBeNull();
    const enter = new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true });
    fireEvent(screen.getByLabelText("房源標題"), enter);
    expect(enter.defaultPrevented).toBe(true);
    expect(apiMock.mock.calls.some(([, init]) => init?.method)).toBe(false);
    expect(screen.getByRole("button", { name: "儲存變更" })).toBeTruthy();
    choose(Array.from({ length: 19 }, () => new File(["x"], "extra.png", { type: "image/png" })));
    expect(screen.getByRole("alert").textContent).toContain("目前已有 2 張，本次選取 19 張，請減少 1 張");
    expect(screen.getAllByAltText(/^房源照片 /)).toHaveLength(2);
    expect(screen.getByLabelText("桌子")).toHaveProperty("checked", true);
    expect(screen.getByLabelText("椅子")).toHaveProperty("checked", false);
    expect(screen.getByLabelText("聯絡電話")).toHaveProperty("value", "0912345678");
    expect(screen.getByLabelText("聯絡身分")).toHaveProperty("value", "agent");
    expect(screen.getByLabelText("捷運")).toHaveProperty("checked", true);
    expect(screen.getByLabelText("生活機能補充說明（選填）")).toHaveProperty("value", "自填生活資訊");
    expect(screen.getByLabelText("交通類型 1")).toHaveProperty("value", "bus");
    expect(screen.getByLabelText("站名 1")).toHaveProperty("value", "原有站點");
    fireEvent.change(screen.getByLabelText("站名 1"), { target: { value: "編輯後站點" } });
    fireEvent.change(screen.getByLabelText("房源標題"), { target: { value: "已編輯" } });
    fireEvent.click(screen.getByRole("button", { name: "設為封面照片 2" }));
    fireEvent.click(screen.getByRole("button", { name: "移除照片 2" }));
    fireEvent.submit(screen.getByRole("form", { name: "房源刊登表單" }));
    await screen.findByText("房源儲存成功！");
    expect(screen.queryByRole("dialog", { name: "設備確認" })).toBeNull();
    expect(screen.queryByRole("form")).toBeNull();
    expect(screen.getByRole("heading", { name: /^我的房源/ })).toBeTruthy();
    const [path, options] = apiMock.mock.calls.find(([, init]) => init?.method === "PUT")!;
    expect(path).toBe("/api/landlord/listings/100");
    expect(options.headers).toEqual({ "If-Match": `"${listing.updated_at}"` });
    expect(JSON.parse((options.body as FormData).get("payload") as string).image_order).toEqual(["existing:1"]);
    expect(JSON.parse((options.body as FormData).get("payload") as string).nearby_transit).toEqual([{ type: "bus", station_name: "編輯後站點" }]);
    expect(JSON.parse((options.body as FormData).get("payload") as string).address).toBe(expectedAddress);
    expect((options.body as FormData).getAll("files")).toEqual([]);
    {
      fireEvent.click(screen.getByRole("button", { name: "發布房源" }));
      await answer();
      await screen.findByText("房源已上架。");

      expect(screen.getByLabelText("刊登狀態：已上架")).toBeTruthy();
      fireEvent.click(screen.getByRole("button", { name: "下架房源" }));
      await answer();
      await screen.findByText("房源已下架。");

    }
  });

  it.each(["pending", "done", "failed"])("allows publishing with analysis %s and republishing without saving photos", async (analysis_status) => {
    const listing = {
      house_id: 100, status: "unpublished", analysis_status,
      form: { title: "狀態測試房源", district: "松山區", rent: 18000 }, images: [],
    };
    apiMock.mockImplementation(async (path) => {
      if (path.endsWith("/config")) return { ...config, enabled: true };
      if (path.endsWith("/equipment-review")) return reviewFixture();
      if (path.endsWith("/publish")) return { ...listing, status: "published" };
      if (path.endsWith("/withdraw")) return { ...listing, status: "withdrawn" };
      return { items: [listing] };
    });
    {
      await act(async () => { render(<LandlordPage />); });
      expect(screen.getByText("狀態測試房源")).toBeTruthy();
      fireEvent.click(screen.getByRole("button", { name: "發布房源" }));
      expect(apiMock.mock.calls.some(([, init]) => init?.method)).toBe(false);
      await answer(false);
      for (const name of ["發布房源", "下架房源", "發布房源"]) {
        fireEvent.click(await screen.findByRole("button", { name }));
        await answer();
        await screen.findByText(name === "發布房源" ? "房源已上架。" : "房源已下架。");
      }
      const mutations = apiMock.mock.calls.filter(([, init]) => init?.method);
      expect(mutations.map(([path]) => path)).toEqual([
        "/api/landlord/listings/100/publish", "/api/landlord/listings/100/withdraw", "/api/landlord/listings/100/publish",
      ]);
      expect(mutations.every(([, init]) => init?.method === "POST" && !init.body)).toBe(true);
    }
  });

  it("keeps the unpublished state when the publication API fails", async () => {
    apiMock.mockImplementation(async (path) => {
      if (path.endsWith("/config")) return { ...config, enabled: true };
      if (path.endsWith("/publish")) throw new Error("刊登狀態更新失敗，請稍後重試。");
      return { items: [{ house_id: 100, status: "unpublished", analysis_status: "pending",
        form: { title: "失敗測試房源", district: "大安區", rent: 15000 }, images: [] }] };
    });
    {
      render(<LandlordPage />);
      await screen.findByText("失敗測試房源");
      fireEvent.click(screen.getByRole("button", { name: "發布房源" }));
      await answer();
      expect((await screen.findByRole("alert")).textContent).toContain("刊登狀態更新失敗");
      expect(screen.getByLabelText("刊登狀態：未上架")).toBeTruthy();
      expect(screen.queryByRole("button", { name: "下架房源" })).toBeNull();
    }
  });


  it.each(["done", "failed"])("edits and saves equipment with analysis %s without publishing", async (status) => {
    let current = reviewFixture({ analysis_status: status, detected_facilities: status === "done" ? ["冷氣"] : [] });
    apiMock.mockImplementation(async (path, init) => {
      if (path.endsWith("/config")) return { ...config, enabled: true };
      if (path.endsWith("/equipment-review")) {
        if (init?.method === "PUT") {
          const payload = JSON.parse(init.body as string);
          current = { ...current, confirmed_facilities: payload.facilities, review_status: "confirmed", snapshot: "b".repeat(64) };
        }
        return current;
      }
      return { items: [{ house_id: 100, status: "unpublished", analysis_status: status,
        form: { title: "設備測試", district: "大安區", rent: 15000 }, images: [] }] };
    });
    render(<LandlordPage />);
    fireEvent.click(await screen.findByRole("button", { name: /^確認設備/ }));
    const card = await screen.findByRole("dialog", { name: "設備確認" });
    await within(card).findByRole("checkbox", { name: "冰箱" });
    fireEvent.click(within(card).getByRole("checkbox", { name: "冰箱" }));
    fireEvent.click(within(card).getByRole("checkbox", { name: "浴缸" }));
    fireEvent.click(within(card).getByRole("button", { name: "儲存確認結果" }));
    await screen.findByText("設備確認結果已儲存，刊登狀態維持不變。");
    expect(screen.queryByRole("dialog", { name: "設備確認" })).toBeNull();
    expect(screen.getByLabelText("設備已確認")).toBeTruthy();
    const mutations = apiMock.mock.calls.filter(([, init]) => init?.method);
    expect(mutations).toHaveLength(1);
    expect(mutations[0][0]).toBe("/api/landlord/listings/100/equipment-review");
    expect(JSON.parse(mutations[0][1].body as string)).toEqual({ facilities: status === "done" ? ["冷氣", "浴缸"] : ["浴缸"], snapshot: "a".repeat(64) });
    expect(screen.getByLabelText("刊登狀態：未上架")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /^確認設備/ }));
    const reopened = await screen.findByRole("dialog", { name: "設備確認" });
    await within(reopened).findByRole("checkbox", { name: "浴缸" });
    fireEvent.click(within(reopened).getByRole("button", { name: "全部清除" }));
    expect(within(reopened).queryByText("設備確認結果已儲存，刊登狀態維持不變。")).toBeNull();
    expect(within(reopened).getAllByRole("checkbox").every((input) => !(input as HTMLInputElement).checked)).toBe(true);
  });

  it.each([false, true])("polls completion without overwriting a dirty draft (%s)", async (dirty) => {
    vi.useFakeTimers();
    let current = reviewFixture({ analysis_enabled: true });
    apiMock.mockImplementation(async (path) => path.endsWith("/config") ? { ...config, enabled: true }
      : path.endsWith("/equipment-review") ? current
      : { items: [{ house_id: 100, status: "unpublished", analysis_status: "pending", form: { title: "分析測試", district: "大安區", rent: 15000 }, images: [] }] });
    const view = render(<LandlordPage />);
    try {
      await act(async () => {});
      fireEvent.click(screen.getByRole("button", { name: /^確認設備/ }));
      await act(async () => {});
      let card = screen.getByRole("dialog", { name: "設備確認" });
      expect(within(card).queryByRole("button", { name: "重新讀取設備" })).toBeNull();
      if (dirty) fireEvent.click(within(card).getByRole("checkbox", { name: "浴缸" }));
      current = reviewFixture({ analysis_status: "done", snapshot: "b".repeat(64), detected_facilities: ["冷氣"] });
      await act(async () => { await vi.advanceTimersByTimeAsync(2500); });
      expect(screen.getByText("照片分析完成，請核對下方設備。")).toBeTruthy();
      expect(screen.getByLabelText("分析狀態：分析完成")).toBeTruthy();
      expect(within(card).getByRole("button", { name: "儲存確認結果" })).toHaveProperty("disabled", dirty);
      if (dirty) {
        expect(within(card).getByRole("checkbox", { name: "浴缸" })).toHaveProperty("checked", true);
        fireEvent.click(within(card).getByRole("button", { name: "取消" }));
        await answer();
        fireEvent.click(screen.getByRole("button", { name: /^確認設備/ }));
        await act(async () => {});
        card = screen.getByRole("dialog", { name: "設備確認" });
      }
      expect(within(card).getByRole("checkbox", { name: "冷氣" })).toHaveProperty("checked", true);
      const calls = apiMock.mock.calls.length;
      await act(async () => { await vi.advanceTimersByTimeAsync(10000); });
      expect(apiMock.mock.calls).toHaveLength(calls);
    } finally { view.unmount(); vi.useRealTimers(); }
  });

  it("stops polling after two minutes without endless loading", async () => {
    vi.useFakeTimers();
    apiMock.mockImplementation(async (path) => path.endsWith("/config") ? { ...config, enabled: true }
      : path.endsWith("/equipment-review") ? reviewFixture({ analysis_enabled: true })
      : { items: [{ house_id: 100, status: "unpublished", analysis_status: "pending", form: { title: "等待上限", district: "大安區", rent: 15000 }, images: [] }] });
    const view = render(<LandlordPage />);
    try {
      await act(async () => {});
      fireEvent.click(screen.getByRole("button", { name: /^確認設備/ }));
      await act(async () => {});
      await act(async () => { await vi.advanceTimersByTimeAsync(122500); });
      expect(screen.getByText(/已停止自動等待/)).toBeTruthy();
      expect(screen.queryByText("正在讀取設備資料…")).toBeNull();
      const calls = apiMock.mock.calls.length;
      await act(async () => { await vi.advanceTimersByTimeAsync(10000); });
      expect(apiMock.mock.calls).toHaveLength(calls);
    } finally { view.unmount(); vi.useRealTimers(); }
  });


  it("aborts a stalled review request without writing or loading forever", async () => {
    vi.useFakeTimers();
    apiMock.mockImplementation(async (path, init) => {
      if (path.endsWith("/config")) return { ...config, enabled: true };
      if (path.endsWith("/equipment-review")) return new Promise((_resolve, reject) => {
        (init?.signal as AbortSignal).addEventListener("abort", () => reject(new Error("aborted")), { once: true });
      });
      return { items: [{ house_id: 100, status: "unpublished", analysis_status: "pending", form: { title: "讀取逾時", district: "大安區", rent: 15000 }, images: [] }] };
    });
    const view = render(<LandlordPage />);
    try {
      await act(async () => {});
      fireEvent.click(screen.getByRole("button", { name: /^確認設備/ }));
      await act(async () => {});
      await act(async () => { await vi.advanceTimersByTimeAsync(15000); });
      expect(screen.getByText("設備資料讀取逾時，請稍後重新讀取。")).toBeTruthy();
      expect(screen.queryByText("正在讀取設備資料…")).toBeNull();
      expect(apiMock.mock.calls.every(([, init]) => !init?.method)).toBe(true);
    } finally { view.unmount(); vi.useRealTimers(); }
  });

  it("selects and clears only the current equipment group and keeps numeric input manual", () => {
    render(<LandlordPage />);
    const equipment = screen.getByRole("group", { name: "設備" });
    const furniture = screen.getByRole("group", { name: "家具" });
    fireEvent.click(within(furniture).getByRole("checkbox", { name: "床" }));
    fireEvent.click(within(equipment).getByRole("button", { name: "全選" }));
    expect(within(equipment).getAllByRole("checkbox").every((input) => (input as HTMLInputElement).checked)).toBe(true);
    fireEvent.click(within(equipment).getByRole("button", { name: "全部清除" }));
    expect(within(equipment).getAllByRole("checkbox").every((input) => !(input as HTMLInputElement).checked)).toBe(true);
    expect(within(furniture).getByRole("checkbox", { name: "床" })).toHaveProperty("checked", true);
    fireEvent.change(screen.getByLabelText("月租金（元）"), { target: { value: "15000" } });
    fireEvent.click(screen.getByRole("button", { name: "增加月租金（元）" }));
    expect(screen.getByLabelText("月租金（元）")).toHaveProperty("value", "16000");
    fireEvent.click(screen.getByRole("button", { name: "減少押金（金額／元）" }));
    expect(screen.getByLabelText("押金（金額／元）")).toHaveProperty("value", "0");
    expect(screen.getByRole("combobox", { name: /縣市/ })).toHaveProperty("value", "台北市");
    expect(screen.queryByRole("link", { name: /返回我的房源/ })).toBeNull();
  });

  it("guards an unsaved form on refresh, link navigation and starting a new form", async () => {
    render(<LandlordPage />);
    const clean = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(clean);
    expect(clean.defaultPrevented).toBe(false);
    fireEvent.change(screen.getByLabelText("房源標題"), { target: { value: "未儲存標題" } });
    const dirty = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(dirty);
    expect(dirty.defaultPrevented).toBe(true);
    {
      fireEvent.click(screen.getByRole("button", { name: "新增房源" }));
      expect(screen.getByLabelText("房源標題")).toHaveProperty("value", "未儲存標題");
      await answer(false);
      const link = document.createElement("a"); link.href = "/search"; link.textContent = "離開"; document.body.append(link);
      expect(fireEvent.click(link)).toBe(false); link.remove();
      await answer(false);
      fireEvent.click(screen.getByRole("button", { name: "新增房源" }));
      await answer();
      expect(screen.getByLabelText("房源標題")).toHaveProperty("value", "");
    }
  });

  it("shows complete photo references in a modal and protects unsaved equipment on close", async () => {
    const review = reviewFixture({ analysis_status: "done", detected_facilities: ["冰箱", "浴缸"], images: [
      { sort_order: 0, url: "/test-one.jpg", status: "done", detections: [{ label: "浴缸", confidence: .975, box: [] }] },
      { sort_order: 1, url: "/test-two.jpg", status: "done", detections: [] },
    ] });
    apiMock.mockImplementation(async (path) => path.endsWith("/config") ? { ...config, enabled: true }
      : path.endsWith("/equipment-review") ? review : { items: [{ house_id: 100, status: "unpublished", analysis_status: "done", form: { title: "彈窗測試", district: "松山區", rent: 25000 }, images: [{ sort_order: 0, url: "/test-one.jpg" }] }] });
    render(<LandlordPage />);
    fireEvent.click(await screen.findByRole("button", { name: /^確認設備/ }));
    const modal = await screen.findByRole("dialog", { name: "設備確認" });
    const photo = await within(modal).findByRole("img", { name: "辨識照片 1" });
    expect(photo.className).toContain("object-contain");
    expect(modal.textContent).not.toMatch(/97[.]5|YOLO|%/);
    expect(within(modal).getByText("未辨識到設備，請手動核對")).toBeTruthy();
    fireEvent.click(within(modal).getByRole("button", { name: "放大辨識照片 1" }));
    const viewer = screen.getByRole("dialog", { name: "房源照片" });
    fireEvent.click(within(viewer).getByRole("button", { name: "下一張" }));
    expect(within(viewer).getByAltText("房源大圖 2").getAttribute("src")).toBe("/test-two.jpg");
    fireEvent.click(within(viewer).getByRole("button", { name: "上一張" }));
    expect(within(viewer).getByAltText("房源大圖 1")).toBeTruthy();
    fireEvent.click(within(viewer).getByRole("button", { name: "關閉房源照片" }));
    expect(document.body.style.overflow).toBe("hidden");
    fireEvent.click(within(modal).getByRole("checkbox", { name: "浴缸" }));
    {
      fireEvent.click(within(modal).getByRole("button", { name: "取消" }));
      expect(screen.getByRole("dialog", { name: "設備確認" })).toBeTruthy();
      await answer(false);
      fireEvent.click(within(modal).getByRole("button", { name: "取消" }));
      await answer();
      expect(screen.queryByRole("dialog", { name: "設備確認" })).toBeNull();
      expect(document.body.style.overflow).toBe("");
      expect(apiMock.mock.calls.every(([, init]) => !init?.method)).toBe(true);
    }
  });

  it("balances Strict Mode setup/cleanup, reopening and nested dialog scroll locks", async () => {
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = "clip";
    const current = reviewFixture({ analysis_status: "done", images: [
      { sort_order: 0, url: "/strict-photo.jpg", status: "done", detections: [] },
    ] });
    apiMock.mockImplementation(async (path) => path.endsWith("/config") ? { ...config, enabled: true }
      : path.endsWith("/equipment-review") ? current : { items: [{ house_id: 100, status: "unpublished", analysis_status: "done", form: { title: "Strict Mode 房源", district: "松山區", rent: 25000 }, images: [] }] });
    const open = vi.spyOn(HTMLDialogElement.prototype, "showModal");
    const close = vi.spyOn(HTMLDialogElement.prototype, "close");
    let view: ReturnType<typeof render> | undefined;
    try {
      await act(async () => { view = render(<StrictMode><LandlordPage /></StrictMode>); });
      fireEvent.click(screen.getByRole("button", { name: /^確認設備/ }));
      let modal = await screen.findByRole("dialog", { name: "設備確認" });
      await within(modal).findByRole("checkbox", { name: "冰箱" });
      // Strict Mode: setup → cleanup(close) → setup，第二次一定以關閉狀態開啟。
      expect(open).toHaveBeenCalledTimes(2);
      expect(close).toHaveBeenCalledTimes(1);
      expect(document.body.style.overflow).toBe("hidden");
      fireEvent.click(within(modal).getByRole("button", { name: "取消" }));
      expect(screen.queryByRole("dialog", { name: "設備確認" })).toBeNull();
      expect(document.body.style.overflow).toBe("clip");
      fireEvent.click(screen.getByRole("button", { name: /^確認設備/ }));
      modal = await screen.findByRole("dialog", { name: "設備確認" });
      await within(modal).findByRole("button", { name: "放大辨識照片 1" });
      fireEvent.click(within(modal).getByRole("button", { name: "放大辨識照片 1" }));
      const photo = screen.getByRole("dialog", { name: "房源照片" });
      expect(document.querySelectorAll("dialog[open]")).toHaveLength(2);
      fireEvent.click(within(photo).getByRole("button", { name: "關閉房源照片" }));
      expect(document.body.style.overflow).toBe("hidden");
      fireEvent.click(within(modal).getByRole("checkbox", { name: "浴缸" }));
      fireEvent(modal, new Event("cancel", { cancelable: true }));
      expect(screen.getByRole("dialog", { name: "請確認" })).toBeTruthy();
      expect((modal as HTMLDialogElement).open).toBe(true);
      expect(document.body.style.overflow).toBe("hidden");
      await answer(false);
      fireEvent(modal, new Event("cancel", { cancelable: true }));
      await answer();
      expect(screen.queryByRole("dialog", { name: "設備確認" })).toBeNull();
      expect(document.body.style.overflow).toBe("clip");
      // 同時卸載兩層 Dialog，也必須回復進入前的捲動設定。
      fireEvent.click(screen.getByRole("button", { name: /^確認設備/ }));
      modal = await screen.findByRole("dialog", { name: "設備確認" });
      fireEvent.click(await within(modal).findByRole("button", { name: "放大辨識照片 1" }));
      view!.unmount();
      expect(document.body.style.overflow).toBe("clip");
    } finally {
      view?.unmount(); open.mockRestore(); close.mockRestore();
      document.body.style.overflow = originalOverflow;
    }
  });

  it("does not call showModal again when the dialog is already open", async () => {
    apiMock.mockImplementation(async (path) => path.endsWith("/config") ? { ...config, enabled: true }
      : path.endsWith("/equipment-review") ? reviewFixture()
      : { items: [{ house_id: 100, status: "unpublished", analysis_status: "pending", form: { title: "開啟狀態測試", district: "大安區", rent: 18000 }, images: [] }] });
    const nativeOpen = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, "open")!.get!;
    let initial = true;
    const state = vi.spyOn(HTMLDialogElement.prototype, "open", "get").mockImplementation(function (this: HTMLDialogElement) {
      // 模擬 DOM 已被開啟（例如保留的 open 狀態），不能再呼叫 showModal。
      if (initial) { initial = false; this.setAttribute("open", ""); }
      return nativeOpen.call(this);
    });
    const open = vi.spyOn(HTMLDialogElement.prototype, "showModal");
    let view: ReturnType<typeof render> | undefined;
    try {
      await act(async () => { view = render(<LandlordPage />); });
      fireEvent.click(screen.getByRole("button", { name: /^確認設備/ }));
      const modal = await screen.findByRole("dialog", { name: "設備確認" });
      expect(open).not.toHaveBeenCalled();
      expect(document.body.style.overflow).toBe("hidden");
      fireEvent.click(within(modal).getByRole("button", { name: "取消" }));
      expect(screen.queryByRole("dialog", { name: "設備確認" })).toBeNull();
      expect(document.body.style.overflow).toBe("");
    } finally { view?.unmount(); state.mockRestore(); open.mockRestore(); }
  });

  it("accepts twenty photos across batches and rejects the entire excess batch with exact counts", () => {
    render(<LandlordPage />);
    const file = () => new File(["photo"], "test.png", { type: "image/png" });
    choose(Array.from({ length: 15 }, file));
    choose(Array.from({ length: 6 }, file));
    expect(screen.getByRole("alert").textContent).toBe("最多只能上傳 20 張照片，目前已有 15 張，本次選取 6 張，請減少 1 張後再上傳。");
    expect(screen.getAllByAltText(/^房源照片 /)).toHaveLength(15);
    choose(Array.from({ length: 5 }, file));
    expect(screen.getAllByAltText(/^房源照片 /)).toHaveLength(20);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(apiMock.mock.calls.every(([, init]) => !init?.method)).toBe(true);
  });

  it("shows field errors, focuses the first error and clears corrected errors without native popups", async () => {
    apiMock.mockImplementation(async (path) => path.endsWith("/config") ? { ...config, enabled: true } : { items: [] });
    render(<LandlordPage />);
    await waitFor(() => expect(screen.getByRole("button", { name: "儲存房源" })).toHaveProperty("disabled", false));
    const form = screen.getByRole("form");
    expect(form).toHaveProperty("noValidate", true);
    fireEvent.submit(form);
    const title = screen.getByLabelText("房源標題");
    expect(title.getAttribute("aria-invalid")).toBe("true");
    expect(document.activeElement).toBe(title);
    expect(screen.getByText("請填寫房源標題。")).toBeTruthy();
    expect(screen.getByText("請填寫路／街。")).toBeTruthy();
    expect(screen.getByText("請填寫門牌號碼。")).toBeTruthy();
    fireEvent.change(title, { target: { value: "已修正" } });
    expect(title.getAttribute("aria-invalid")).toBe("false");
    expect(screen.queryByText("請填寫房源標題。")).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(apiMock.mock.calls.every(([, init]) => !init?.method)).toBe(true);
  });

  it("saves a new structured address without opening equipment review, then returns to the list", async () => {
    apiMock.mockImplementation(async (path, init) => {
      if (path.endsWith("/config")) return { ...config, enabled: true };
      if (init?.method === "POST") return { house_id: 101, status: "unpublished", analysis_status: "pending", form: { title: "測試房源", district: "大安區", rent: 15000 }, images: [] };
      return { items: [] };
    });
    render(<LandlordPage />);
    await waitFor(() => expect(screen.getByRole("button", { name: "儲存房源" })).toHaveProperty("disabled", false));
    completeForm();
    fireEvent.change(screen.getByLabelText("段"), { target: { value: "五" } });
    fireEvent.change(screen.getByLabelText("巷"), { target: { value: "二十之三" } });
    choose([new File(["photo"], "photo.png", { type: "image/png" })]);
    const input = screen.getByLabelText("房源標題");
    expect(fireEvent.keyDown(input, { key: "Enter", code: "Enter" })).toBe(false);
    expect(apiMock.mock.calls.some(([, init]) => init?.method)).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "儲存房源" }));
    await screen.findByText("房源儲存成功！");
    const [, init] = apiMock.mock.calls.find(([, options]) => options?.method)!;
    expect(JSON.parse(init.body.get("payload")).address).toBe("測試路五段二十之三巷1號");
    expect(screen.queryByRole("form")).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(apiMock.mock.calls.some(([path]) => path.endsWith("/equipment-review"))).toBe(false);
  });

  it.each(["第 1 張照片未通過安全審核，請更換照片。本次照片均未儲存。", "審核服務暫時無法使用，請稍後再試。本次照片均未儲存。"])("shows photo moderation state and retains the draft on rejection: %s", async (message) => {
    let reject: (error: Error) => void = () => {};
    apiMock.mockImplementation((path, init) => {
      if (path.endsWith("/config")) return Promise.resolve({ ...config, enabled: true, nsfw_enabled: true });
      if (init?.method === "POST") return new Promise((_, rejectRequest) => { reject = rejectRequest; });
      return Promise.resolve({ items: [] });
    });
    render(<LandlordPage />);
    await waitFor(() => expect(screen.getByRole("button", { name: "儲存房源" })).toHaveProperty("disabled", false));
    completeForm(); choose([new File(["preview"], "photo.png", { type: "image/png" })]);
    fireEvent.submit(screen.getByRole("form"));
    expect(screen.getByText("照片上傳與安全審核中，請稍候…")).toBeTruthy();
    await act(async () => { reject(new Error(message)); });
    expect(screen.getByRole("alert").textContent).toBe(message);
    expect(screen.getByLabelText("房源標題")).toHaveProperty("value", "測試房源");
    expect(screen.getByAltText("房源照片 1")).toBeTruthy();
    expect(screen.queryByText("照片上傳與安全審核中，請稍候…")).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "移除照片 1" }));
    expect(screen.queryByRole("alert")).toBeNull();
    expect(apiMock.mock.calls.some(([path]) => path.endsWith("/equipment-review"))).toBe(false);
  });


  it.each(["network", "proxy"])("keeps the create request key and draft after an ambiguous %s failure", async (failure) => {
    let attempts = 0;
    apiMock.mockImplementation(async (path, init) => {
      if (path.endsWith("/config")) return { ...config, enabled: true };
      if (init?.method === "POST") {
        attempts++;
        if (attempts === 1) throw failure === "network"
          ? new Error("無法連線到後端，請確認 API 已啟動且網路可達")
          : Object.assign(new Error("請求失敗"), { status: 504 });
        return { house_id: 100, status: "unpublished", analysis_status: "pending",
          form: { title: "測試房源", district: "大安區", rent: 15000 }, images: [] };
      }
      return { items: [] };
    });
    render(<LandlordPage />);
    await waitFor(() => expect(screen.getByRole("button", { name: "儲存房源" })).toHaveProperty("disabled", false));
    completeForm(); choose([new File(["preview"], "photo.png", { type: "image/png" })]);
    fireEvent.submit(screen.getByRole("form"));
    expect((await screen.findByRole("alert")).textContent).toContain("儲存結果尚未確認");
    expect(screen.getByLabelText("房源標題")).toHaveProperty("value", "測試房源");
    expect(screen.getByAltText("房源照片 1")).toBeTruthy();
    expect(attempts).toBe(1); // 不自動重新上傳。
    fireEvent.submit(screen.getByRole("form"));
    await screen.findByText("房源儲存成功！");
    const bodies = apiMock.mock.calls.filter(([, init]) => init?.method === "POST")
      .map(([, init]) => JSON.parse(init.body.get("payload")));
    expect(bodies).toHaveLength(2);
    expect(bodies[1].request_key).toBe(bodies[0].request_key);
  });
  it("switches Taipei/New Taipei districts and clears the previous selection", async () => {
    apiMock.mockImplementation(async (path) => path.endsWith("/config") ? { ...config, enabled: true } : { items: [] });
    render(<LandlordPage />);
    const city = screen.getByLabelText("縣市");
    const district = screen.getByLabelText("行政區");
    expect(within(district).getAllByRole("option")).toHaveLength(13);
    fireEvent.change(city, { target: { value: "新北市" } });
    expect(district).toHaveProperty("value", "");
    expect(within(district).getAllByRole("option")).toHaveLength(30);
    expect(within(district).queryByRole("option", { name: "大安區" })).toBeNull();
    fireEvent.change(district, { target: { value: "烏來區" } });
    fireEvent.change(city, { target: { value: "台北市" } });
    expect(district).toHaveProperty("value", "");
    expect(within(district).queryByRole("option", { name: "烏來區" })).toBeNull();
  });

  it("saves optional blanks and reloads city, rent inclusions and contact consent", async () => {
    let saved: Record<string, any> | null = null;
    apiMock.mockImplementation(async (path, init) => {
      if (path.endsWith("/config")) return { ...config, enabled: true };
      if (init?.method === "POST") saved = JSON.parse(init.body.get("payload"));
      if (init?.method === "POST" || path.endsWith("/listings/100")) return {
        house_id: 100, status: "unpublished", analysis_status: "pending", updated_at: "2026-11-03T00:00:00Z",
        form: saved, images: [{ sort_order: 0, url: "/local-mock.png" }],
      };
      return { items: [] };
    });
    render(<LandlordPage />);
    await waitFor(() => expect(screen.getByRole("button", { name: "儲存房源" })).toHaveProperty("disabled", false));
    completeForm();
    fireEvent.change(screen.getByLabelText("縣市"), { target: { value: "新北市" } });
    fireEvent.change(screen.getByLabelText("行政區"), { target: { value: "板橋區" } });
    fireEvent.change(screen.getByLabelText("建築總樓層"), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("房源特色"), { target: { value: "" } });
    const rent = within(screen.getByRole("region", { name: "租金資訊" }));
    fireEvent.change(screen.getByLabelText("電費計算方式"), { target: { value: "台電繳費" } });
    fireEvent.change(screen.getByLabelText("水費計算方式"), { target: { value: "台水繳費" } });
    fireEvent.click(rent.getByRole("checkbox", { name: "水費" }));
    expect(screen.queryByLabelText("水費計算方式")).toBeNull();
    fireEvent.click(rent.getByRole("checkbox", { name: "無" }));
    expect(rent.getByRole("checkbox", { name: "水費" })).toHaveProperty("checked", false);
    expect(screen.getByLabelText("水費計算方式")).toBeTruthy();
    fireEvent.click(rent.getByRole("checkbox", { name: "水費" }));
    fireEvent.change(screen.getByLabelText("管理費（元／月）"), { target: { value: "500" } });
    fireEvent.click(rent.getByRole("checkbox", { name: "管理費" }));
    expect(rent.getByRole("checkbox", { name: "管理費" })).toHaveProperty("checked", true);
    expect(screen.queryByLabelText("管理費（元／月）")).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "同意在已上架房源詳情公開以上聯絡資料" }));
    choose([new File(["preview"], "photo.png", { type: "image/png" })]);
    fireEvent.submit(screen.getByRole("form"));
    await screen.findByText("房源儲存成功！");
    expect(saved).toMatchObject({ city: "新北市", district: "板橋區", total_floor: null, description: "",
      rent_includes: ["水費", "管理費"], management_fee: 0, water_fee_method: null, electricity_fee_method: "台電繳費", publish_contact: true });
    fireEvent.click(screen.getByRole("button", { name: "編輯房源" }));
    await screen.findByRole("button", { name: "儲存變更" });
    expect(screen.getByLabelText("縣市")).toHaveProperty("value", "新北市");
    expect(screen.getByLabelText("行政區")).toHaveProperty("value", "板橋區");
    expect(screen.getByLabelText("建築總樓層")).toHaveProperty("value", "");
    expect(screen.getByLabelText("房源特色")).toHaveProperty("value", "");
    expect(screen.getByLabelText("電費計算方式")).toHaveProperty("value", "台電繳費");
    expect(within(screen.getByRole("region", { name: "租金資訊" })).getByRole("checkbox", { name: "管理費" })).toHaveProperty("checked", true);
    expect(screen.getByRole("checkbox", { name: "同意在已上架房源詳情公開以上聯絡資料" })).toHaveProperty("checked", true);
  });

  it("requires explicit rent inclusion and hides only included fee settings", async () => {
    apiMock.mockImplementation(async (path) => path.endsWith("/config") ? { ...config, enabled: true } : { items: [] });
    render(<LandlordPage />);
    await waitFor(() => expect(screen.getByRole("button", { name: "儲存房源" })).toHaveProperty("disabled", false));
    const rent = within(screen.getByRole("region", { name: "租金資訊" }));
    expect(rent.getByRole("checkbox", { name: "無" })).toHaveProperty("checked", false);
    fireEvent.submit(screen.getByRole("form"));
    expect(screen.getByText("租金包含為必選項目，請至少選擇一項。")).toBeTruthy();
    expect(apiMock.mock.calls.every(([, init]) => !init?.method)).toBe(true);
    fireEvent.click(rent.getByRole("checkbox", { name: "無" }));
    expect(screen.getByLabelText("水費計算方式")).toBeTruthy();
    expect(screen.getByLabelText("電費計算方式")).toBeTruthy();
    expect(screen.getByLabelText("管理費（元／月）")).toBeTruthy();
    for (const [fee, field] of [["水費", "水費計算方式"], ["電費", "電費計算方式"], ["管理費", "管理費（元／月）"]]) {
      fireEvent.click(rent.getByRole("checkbox", { name: fee }));
      expect(screen.queryByLabelText(field)).toBeNull();
      expect(rent.getByRole("checkbox", { name: "無" })).toHaveProperty("checked", false);
    }
    fireEvent.click(rent.getByRole("checkbox", { name: "無" }));
    expect(screen.getByLabelText("水費計算方式")).toHaveProperty("value", "");
    expect(screen.getByLabelText("電費計算方式")).toHaveProperty("value", "");
    expect(screen.getByLabelText("管理費（元／月）")).toHaveProperty("value", "0");
  });

  it.each(["unpublished", "published", "withdrawn"])("only shares a public listing (%s)", async (status) => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    const old = Object.getOwnPropertyDescriptor(navigator, "clipboard");
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    try {
      apiMock.mockImplementation(async (path) => path.endsWith("/config") ? { ...config, enabled: true }
        : { items: [{ house_id: 100, status, analysis_status: "done", form: { title: "分享測試", district: "板橋區", rent: 15000 }, images: [] }] });
      render(<LandlordPage />);
      const share = await screen.findByRole("button", { name: "分享房源" });
      expect(screen.getByText("新北市 · 板橋區")).toBeTruthy();
      expect(share).toHaveProperty("disabled", status !== "published");
      fireEvent.click(share);
      if (status === "published") {
        await screen.findByText("連結已複製");
        expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/listing/100`);
      } else expect(writeText).not.toHaveBeenCalled();
    } finally {
      if (old) Object.defineProperty(navigator, "clipboard", old);
      else Reflect.deleteProperty(navigator, "clipboard");
    }
  });

  it("keeps equipment choices after failure and closes only after a successful retry", async () => {
    let finish: ((result: unknown) => void) | null = null;
    let attempts = 0;
    apiMock.mockImplementation(async (path, init) => {
      if (path.endsWith("/config")) return { ...config, enabled: true };
      if (path.endsWith("/equipment-review")) {
        if (init?.method === "PUT") {
          if (++attempts === 1) throw new Error("設備儲存失敗");
          return new Promise((resolve) => { finish = resolve; });
        }
        return reviewFixture();
      }
      return { items: [{ house_id: 100, status: "unpublished", analysis_status: "failed", form: { title: "確認測試", district: "大安區", rent: 15000 }, images: [] }] };
    });
    render(<LandlordPage />);
    fireEvent.click(await screen.findByRole("button", { name: /^確認設備/ }));
    const modal = await screen.findByRole("dialog", { name: "設備確認" });
    fireEvent.click(await within(modal).findByRole("checkbox", { name: "浴缸" }));
    fireEvent.click(within(modal).getByRole("button", { name: "儲存確認結果" }));
    await within(modal).findByText("設備儲存失敗");
    expect(within(modal).getByRole("checkbox", { name: "浴缸" })).toHaveProperty("checked", true);
    fireEvent.click(within(modal).getByRole("button", { name: "儲存確認結果" }));
    expect(screen.getByRole("dialog", { name: "設備確認" })).toBeTruthy();
    await act(async () => { finish!(reviewFixture({ confirmed_facilities: ["冰箱", "浴缸"], review_status: "confirmed" })); });
    expect(screen.queryByRole("dialog", { name: "設備確認" })).toBeNull();
    expect(screen.getByLabelText("設備已確認")).toBeTruthy();
  });

});
