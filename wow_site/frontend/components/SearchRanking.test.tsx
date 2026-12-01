import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import { SearchRanking } from "./SearchRanking";
import { detectRankOverlaps } from "@/lib/rank-overlaps";
import type { Criteria, Meta, RankMeta, SearchPreferences } from "@/lib/types";

const catalog: Meta = {
  districts: ["大安區"],
  rental_types: { "1": "整層住家", "2": "獨立套房", "3": "分租套房", "4": "雅房" },
  furniture: { window: "窗戶" },
  amenities: { has_elevator: "電梯" },
  basic_item_keys: ["has_tv", "window"],
};

const rankMeta: RankMeta = {
  enabled: true,
  total: 100,
  candidate_total: 100,
  medians: { bedrooms: 2, bathrooms: 1, living_rooms: 1, floor_ratio: 0.5 },
  advantage_ranges: { bedrooms: 2, bathrooms: 2, living_rooms: 2 },
  unknown_total: 0,
};

function criteria(overrides: Partial<Criteria> = {}): Criteria {
  return {
    rent_min: null,
    rent_max: 20000,
    rental_types: [1, 2, 3, 4],
    districts: ["大安區"],
    bedrooms: null,
    living_rooms: null,
    bathrooms: null,
    area_min: null,
    area_max: null,
    furniture: [],
    amenities: [],
    page: 1,
    page_size: 20,
    ...overrides,
  };
}

function preferences(
  priorities: SearchPreferences["priorities"]
): SearchPreferences {
  return { version: 1, priorities };
}

describe("SearchRanking overlap warnings", () => {
  test("renders an elevator warning with remove-priority and remove-required actions", async () => {
    const user = userEvent.setup();
    const nextCriteria = criteria({
      amenities: [{ label: "has_elevator", role: "required" }],
    });
    const nextPreferences = preferences([
      { key: "elevator", threshold: null },
      { key: "mrt_500", threshold: null },
      { key: "bedrooms", threshold: 2 },
    ]);
    const overlaps = detectRankOverlaps(nextCriteria, nextPreferences, {
      amenities: catalog.amenities,
      furniture: catalog.furniture,
      basicItemKeys: catalog.basic_item_keys,
      medians: rankMeta.medians,
    });
    const onChange = vi.fn();
    const onClearRequired = vi.fn();

    render(
      <SearchRanking
        rankMeta={rankMeta}
        total={100}
        preferences={nextPreferences}
        criteria={nextCriteria}
        overlaps={overlaps}
        reranking={false}
        onPreferencesChange={onChange}
        onClearRequired={onClearRequired}
      />
    );

    expect(
      screen.getByText(/電梯同時出現在必要設施與優先條件/)
    ).toBeTruthy();
    expect(screen.queryByText(/分數已被必要條件保證/)).toBeNull();

    await user.click(
      screen.getByRole("button", { name: "移除必要條件" })
    );
    expect(onClearRequired).toHaveBeenCalledWith("has_elevator");

    await user.click(
      screen.getByRole("button", { name: "移除這項優先條件" })
    );
    expect(onChange).toHaveBeenCalledTimes(1);
    const updated = onChange.mock.calls[0][0] as SearchPreferences;
    expect(updated.priorities.map((item) => item.key)).toEqual([
      "mrt_500",
      "bedrooms",
    ]);
  });

  test("suggests N+1 for a room overlap without searching", async () => {
    const user = userEvent.setup();
    const nextCriteria = criteria({
      rental_types: [1],
      bedrooms: 3,
    });
    const nextPreferences = preferences([
      { key: "bedrooms", threshold: 2 },
      { key: "mrt_500", threshold: null },
      { key: "elevator", threshold: null },
    ]);
    const overlaps = detectRankOverlaps(nextCriteria, nextPreferences, {
      amenities: catalog.amenities,
      furniture: catalog.furniture,
      basicItemKeys: catalog.basic_item_keys,
      medians: rankMeta.medians,
    });
    const onChange = vi.fn();

    render(
      <SearchRanking
        rankMeta={rankMeta}
        total={100}
        preferences={nextPreferences}
        criteria={nextCriteria}
        overlaps={overlaps}
        reranking={false}
        onPreferencesChange={onChange}
        onClearRequired={vi.fn()}
      />
    );

    expect(
      screen.getByText("臥室必要條件已保證優先條件")
    ).toBeTruthy();
    expect(onChange).not.toHaveBeenCalled();

    await user.click(
      screen.getByRole("button", { name: "建議設為至少 4 房" })
    );

    expect(onChange).toHaveBeenCalledTimes(1);
    const updated = onChange.mock.calls[0][0] as SearchPreferences;
    expect(
      updated.priorities.find((item) => item.key === "bedrooms")?.threshold
    ).toBe(4);
    expect(
      nextPreferences.priorities.find((item) => item.key === "bedrooms")?.threshold
    ).toBe(2);
  });

  test("shows warnings with two priorities because 1–8 are allowed", () => {
    const nextCriteria = criteria({
      amenities: [{ label: "has_elevator", role: "required" }],
    });
    const nextPreferences = preferences([
      { key: "elevator", threshold: null },
      { key: "mrt_500", threshold: null },
    ]);
    const overlaps = detectRankOverlaps(nextCriteria, nextPreferences, {
      amenities: catalog.amenities,
      furniture: catalog.furniture,
      basicItemKeys: catalog.basic_item_keys,
      medians: rankMeta.medians,
    });

    render(
      <SearchRanking
        rankMeta={rankMeta}
        total={100}
        preferences={nextPreferences}
        criteria={nextCriteria}
        overlaps={overlaps}
        reranking={false}
        onPreferencesChange={vi.fn()}
        onClearRequired={vi.fn()}
      />
    );

    expect(
      screen.getByText(/電梯同時出現在必要設施與優先條件/)
    ).toBeTruthy();
  });

  test("changes an area band threshold", async () => {
    const user = userEvent.setup();
    const nextPreferences = preferences([{ key: "area", threshold: 20 }]);
    const onChange = vi.fn();

    render(
      <SearchRanking
        rankMeta={rankMeta}
        total={100}
        preferences={nextPreferences}
        criteria={criteria()}
        overlaps={[]}
        reranking={false}
        onPreferencesChange={onChange}
        onClearRequired={vi.fn()}
      />
    );

    await user.selectOptions(screen.getByLabelText("房屋坪數門檻"), "30");
    expect(onChange).toHaveBeenCalledTimes(1);
    const updated = onChange.mock.calls[0][0] as SearchPreferences;
    expect(
      updated.priorities.find((item) => item.key === "area")?.threshold
    ).toBe(30);
  });

  test("allows 8 priorities and changes a transit distance threshold", async () => {
    const user = userEvent.setup();
    const nextPreferences = preferences([
      { key: "elevator", threshold: null },
      { key: "mrt_500", threshold: 500 },
      { key: "bus_500", threshold: 300 },
      { key: "area", threshold: 20 },
      { key: "bathrooms", threshold: 1 },
      { key: "bedrooms", threshold: 2 },
      { key: "high_floor", threshold: 3 },
      { key: "parking", threshold: null },
    ]);
    const onChange = vi.fn();

    render(
      <SearchRanking
        rankMeta={rankMeta}
        total={100}
        preferences={nextPreferences}
        criteria={criteria()}
        overlaps={[]}
        reranking={false}
        onPreferencesChange={onChange}
        onClearRequired={vi.fn()}
      />
    );

    expect(screen.getByText("已選 8 / 8 項")).toBeTruthy();
    expect(screen.getByText("已選滿 8 項")).toBeTruthy();

    await user.selectOptions(screen.getByLabelText("近捷運門檻"), "1000");
    expect(onChange).toHaveBeenCalledTimes(1);
    const updated = onChange.mock.calls[0][0] as SearchPreferences;
    expect(
      updated.priorities.find((item) => item.key === "mrt_500")?.threshold
    ).toBe(1000);
  });
});

describe("SearchRanking score help", () => {
  test("opens the scoring explanation on hover and closes with Escape", async () => {
    const user = userEvent.setup();

    render(
      <SearchRanking
        rankMeta={rankMeta}
        total={100}
        preferences={preferences([])}
        criteria={criteria()}
        overlaps={[]}
        reranking={false}
        onPreferencesChange={vi.fn()}
        onClearRequired={vi.fn()}
      />
    );

    const trigger = screen.getByRole("button", { name: "分數是如何計算的?" });
    expect(trigger.getAttribute("aria-expanded")).toBe("false");

    await user.hover(trigger);
    expect(trigger.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByText(/總分 100 分/)).toBeTruthy();

    await user.keyboard("{Escape}");
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByText(/總分 100 分/)).toBeNull();

    await user.click(trigger);
    expect(screen.getByText(/總分 100 分/)).toBeTruthy();
    await user.click(trigger);
    expect(screen.queryByText(/總分 100 分/)).toBeNull();
  });

  test("closes with the close button", async () => {
    const user = userEvent.setup();

    render(
      <SearchRanking
        rankMeta={rankMeta}
        total={100}
        preferences={preferences([])}
        criteria={criteria()}
        overlaps={[]}
        reranking={false}
        onPreferencesChange={vi.fn()}
        onClearRequired={vi.fn()}
      />
    );

    await user.click(screen.getByRole("button", { name: "分數是如何計算的?" }));
    await user.click(screen.getByRole("button", { name: "關閉" }));
    expect(screen.queryByText(/總分 100 分/)).toBeNull();
  });
});
