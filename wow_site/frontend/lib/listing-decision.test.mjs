import test from "node:test";
import assert from "node:assert/strict";
import { buildDecision, formatLayout } from "./listing-decision.ts";

function make(overrides = {}) {
  return {
    id: 1,
    title: "測試刊登",
    rent: 30000,
    kind: 1,
    rental_type: "整層住家",
    district: "大安區",
    area_ping: 25,
    bedrooms: 2,
    living_rooms: 1,
    bathrooms: 1,
    floor: 3,
    total_floor: 5,
    mrt_distance_m: 300,
    image_url: null,
    image_count: 6,
    source_url: "https://rent.591.com.tw/1",
    furniture: [],
    amenities: ["冷氣", "冰箱", "可養寵物"],
    preferred_hits: 0,
    preferred_total: 0,
    preferred_matched: [],
    inferred: true,
    description: "測試描述",
    full_address: "台北市大安區測試路 1 號",
    latitude: 25.03,
    longitude: 121.56,
    upload_date: "2026-09-21",
    radar: {
      cohort: { label: "大安區・整層住家", sample_size: 120, fallback: false },
      axes: [
        { key: "rent", label: "租金", value: 30000, score: 80, better: "lower" },
        { key: "area", label: "空間", value: 25, score: 70, better: "higher" },
        {
          key: "rent_per_ping",
          label: "每坪租金",
          value: 1200,
          score: 75,
          better: "lower",
        },
        { key: "mrt", label: "捷運", value: 300, score: 65, better: "lower" },
        { key: "amenities", label: "設備", value: 3, score: 50, better: "higher" },
      ],
    },
    images: [{ position: 1, url: "https://example.com/1.jpg" }],
    furniture_present: {},
    ...overrides,
  };
}

function withMrtDistance(radar, value, score) {
  return {
    ...radar,
    axes: radar.axes.map((axis) =>
      axis.key === "mrt" ? { ...axis, value, score } : axis
    ),
  };
}

test("完整資料：租金偏低、有優點、可信度高", () => {
  const decision = buildDecision(make());
  assert.equal(decision.rent.level, "low");
  assert.match(decision.rent.detail, /租金比 80% 的同類低/);
  assert.equal(decision.credibility.level, "high");
  assert.ok(decision.strengths.some((item) => item.includes("坪數")));
  assert.equal(decision.cautions.length, 0);
});

test("缺資料：不硬猜租金，列缺口並給低可信度", () => {
  const decision = buildDecision(
    make({
      area_ping: null,
      bedrooms: null,
      living_rooms: null,
      bathrooms: null,
      mrt_distance_m: null,
      image_count: 0,
      images: [],
      inferred: false,
      upload_date: null,
      description: null,
      source_url: null,
      full_address: null,
      amenities: [],
      radar: null,
    })
  );
  assert.equal(decision.rent.level, "unknown");
  assert.equal(decision.credibility.level, "low");
  assert.ok(decision.cautions.includes("尚未提供坪數"));
  assert.ok(
    decision.cautions.includes("尚未提供捷運距離，無法判斷交通便利度")
  );
  assert.ok(decision.cautions.includes("尚未提供房廳衛格局"));
  assert.ok(decision.cautions.includes("沒有照片可核對屋況"));
});

test("放寬比較範圍：租金合理，但可信度降為中", () => {
  const decision = buildDecision(
    make({
      radar: {
        cohort: { label: "台北市・雅房", sample_size: 40, fallback: true },
        axes: [
          { key: "rent", label: "租金", value: 8000, score: 50, better: "lower" },
          { key: "area", label: "空間", value: 8, score: 50, better: "higher" },
          {
            key: "rent_per_ping",
            label: "每坪租金",
            value: 1000,
            score: 50,
            better: "lower",
          },
          { key: "mrt", label: "捷運", value: 500, score: 50, better: "lower" },
          { key: "amenities", label: "設備", value: 3, score: 50, better: "higher" },
        ],
      },
    })
  );
  assert.equal(decision.rent.level, "fair");
  assert.equal(decision.rent.label, "合理");
  assert.equal(decision.credibility.level, "medium");
  assert.ok(decision.cautions.includes("同類樣本較少，已放寬比較範圍"));
});

test("格局缺值顯示尚未提供", () => {
  assert.equal(formatLayout(make()), "2房1廳1衛");
  assert.equal(
    formatLayout(make({ bedrooms: null, living_rooms: null, bathrooms: null })),
    "尚未提供"
  );
});

test("非整層住家不提醒尚未提供房廳衛格局", () => {
  const decision = buildDecision(
    make({ kind: 2, bedrooms: null, living_rooms: null, bathrooms: null })
  );

  assert.ok(!decision.cautions.includes("尚未提供房廳衛格局"));
});

test("捷運超過 500 公尺不列優點，改列注意事項", () => {
  const base = make();
  const decision = buildDecision(
    make({
      mrt_distance_m: 800,
      radar: withMrtDistance(base.radar, 800, 90),
    })
  );

  assert.ok(!decision.strengths.some((item) => item.includes("捷運")));
  assert.ok(decision.cautions.includes("距捷運 800 公尺，交通便利性需確認"));
});

test("捷運 500 公尺仍列優點，501 公尺不列", () => {
  const near = buildDecision(
    make({
      mrt_distance_m: 500,
      radar: withMrtDistance(make().radar, 500, 65),
    })
  );
  assert.ok(near.strengths.some((item) => item.includes("捷運")));
  assert.ok(!near.cautions.some((item) => item.includes("距捷運")));

  const far = buildDecision(
    make({
      mrt_distance_m: 501,
      radar: withMrtDistance(make().radar, 501, 65),
    })
  );
  assert.ok(!far.strengths.some((item) => item.includes("捷運")));
  assert.ok(far.cautions.includes("距捷運 501 公尺，交通便利性需確認"));
});

test("房東分析文字不使用 591 來源或要求外站連結", () => {
  const result = buildDecision(make({ source: "landlord", source_url: null,
    listing_facilities: ["冷氣", "冰箱", "洗衣機", "電視", "熱水器", "床", "沙發", "衣櫃"], radar: null }));
  assert.equal(JSON.stringify(result).includes("591"), false);
  assert.ok(result.strengths.some((text) => text.includes("房東提供 8 項設備")));
  assert.equal(result.cautions.includes("尚未提供原始刊登連結"), false);
});
