import { render, screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";
import { SearchSummary } from "./SearchSummary";
import { detectRankOverlaps } from "@/lib/rank-overlaps";
import type { Criteria, Meta, SearchPreferences } from "@/lib/types";

const meta: Meta = {
  districts: ["大安區"],
  rental_types: { "1": "整層住家", "2": "獨立套房", "3": "分租套房", "4": "雅房" },
  furniture: { window: "窗戶" },
  amenities: { has_elevator: "電梯", has_tv: "電視" },
  basic_item_keys: ["has_tv", "window"],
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

describe("SearchSummary", () => {
  test("shows applied conditions and overlap summary with a ranking link", () => {
    const nextCriteria = criteria({
      amenities: [{ label: "has_elevator", role: "required" }],
    });
    const nextPreferences = preferences([
      { key: "elevator", threshold: null },
      { key: "mrt_500", threshold: 500 },
      { key: "bus_500", threshold: 300 },
      { key: "bedrooms", threshold: 2 },
    ]);
    const overlaps = detectRankOverlaps(nextCriteria, nextPreferences, {
      amenities: meta.amenities,
      furniture: meta.furniture,
      basicItemKeys: meta.basic_item_keys,
      medians: { bedrooms: 2, bathrooms: 1, living_rooms: 1 },
    });

    render(
      <SearchSummary
        meta={meta}
        criteria={nextCriteria}
        preferences={nextPreferences}
        overlaps={overlaps}
      />
    );

    expect(screen.getByText("目前搜尋偏好")).toBeTruthy();
    expect(screen.getByText("月租 ≤ 20,000")).toBeTruthy();
    expect(screen.getByText("大安區")).toBeTruthy();
    expect(screen.getByText(/近捷運 ≤ 500 m/)).toBeTruthy();
    expect(screen.getByText(/離公車站近 ≤ 300 m/)).toBeTruthy();
    expect(
      screen.getByText(/電梯同時出現在必要設施與優先條件/)
    ).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "查看與處理 →" }).getAttribute("href")
    ).toBe("#ranking");
  });

  test("shows an area priority band", () => {
    render(
      <SearchSummary
        meta={meta}
        criteria={criteria({ rent_max: null, districts: [], rental_types: [] })}
        preferences={preferences([{ key: "area", threshold: 20 }])}
        overlaps={[]}
      />
    );

    expect(screen.getByText(/房屋坪數 20–30 坪/)).toBeTruthy();
  });

  test("shows at-least room conditions and the 0-priority warning", () => {
    const nextCriteria = criteria({
      rent_max: null,
      districts: [],
      rental_types: [1],
      bedrooms: 3,
    });

    render(
      <SearchSummary
        meta={meta}
        criteria={nextCriteria}
        preferences={preferences([])}
        overlaps={[]}
      />
    );

    expect(screen.getByText(/至少 3 房/)).toBeTruthy();
    expect(screen.getByText(/篩選不夠詳細/)).toBeTruthy();
    expect(screen.queryByText("查看與處理 →")).toBeNull();
  });

  test("shows +X when a column has more than three items", () => {
    const nextCriteria = criteria({
      rental_types: [1],
      bedrooms: 3,
    });

    render(
      <SearchSummary
        meta={meta}
        criteria={nextCriteria}
        preferences={preferences([])}
        overlaps={[]}
      />
    );

    expect(screen.getByText(/\+\s*1\s*項/)).toBeTruthy();
  });
});
