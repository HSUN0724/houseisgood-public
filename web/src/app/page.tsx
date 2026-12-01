"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import type {
  EvidenceItem,
  ListingRecommendation,
  RequirementKey,
  RecommendationResponse,
} from "@/types/recommendation";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

const propertyTypes = [
  ["", "不限房型"],
  ["整層住家", "整層住家"],
  ["獨立套房", "獨立套房"],
  ["分租套房", "分租套房"],
  ["雅房", "雅房"],
];

const taipeiDistricts = [
  "中正區",
  "大同區",
  "中山區",
  "松山區",
  "大安區",
  "萬華區",
  "信義區",
  "士林區",
  "北投區",
  "內湖區",
  "南港區",
  "文山區",
];

const requirementOptions: [RequirementKey, string][] = [
  ["pet_friendly", "可養寵物"],
  ["cooking_allowed", "可開伙"],
  ["balcony", "有陽台"],
  ["elevator", "有電梯"],
  ["air_conditioning", "有冷氣"],
  ["washing_machine", "有洗衣機"],
  ["refrigerator", "有冰箱"],
  ["bed", "有床"],
  ["wardrobe", "有衣櫃"],
  ["parking", "有車位"],
];

const requirementLabels = Object.fromEntries(requirementOptions) as Record<
  RequirementKey,
  string
>;

const evidenceLabels: Record<EvidenceItem["status"], string> = {
  present: "照片有拍到",
  not_seen_in_photo: "照片中未見",
  undetermined: "照片無法判斷",
  not_applicable: "不適用",
  service_failed: "分析服務暫時失敗",
};

function formatRent(rent: number | null): string {
  return rent === null ? "請洽刊登" : rent.toLocaleString("zh-TW");
}

function scoreLabel(listing: ListingRecommendation): string {
  if (listing.score?.status !== "available") return "尚未評分";
  const gradeLabels = {
    poor: "劣",
    fair: "中",
    good: "優",
    excellent: "超級優",
  };
  const grade = listing.score.grade
    ? gradeLabels[listing.score.grade]
    : "等級待確認";
  return listing.score.total_score === null
    ? grade
    : `${grade}・${listing.score.total_score} 分`;
}

function ListingPhotos({ listing }: { listing: ListingRecommendation }) {
  const [activeImage, setActiveImage] = useState(0);
  const [isPhotoOpen, setIsPhotoOpen] = useState(false);
  const images = listing.image_urls;

  const moveImage = useCallback(
    (direction: number) => {
      setActiveImage(
        (current) =>
          (current + direction + images.length) % images.length,
      );
    },
    [images.length],
  );

  useEffect(() => {
    if (!isPhotoOpen) return;

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setIsPhotoOpen(false);
      }

      if (event.key === "ArrowLeft" && images.length > 1) {
        moveImage(-1);
      }

      if (event.key === "ArrowRight" && images.length > 1) {
        moveImage(1);
      }
    };

    const originalOverflow = document.body.style.overflow;

    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", handleKeyDown);

    return () => {
      document.body.style.overflow = originalOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [isPhotoOpen, images.length, moveImage]);

  if (images.length === 0) {
    return (
      <div className="photo-stage photo-empty" aria-label="房源照片">
        <span>房源照片</span>
        <small>刊登尚未提供照片</small>
      </div>
    );
  }



  return (
    <>
      <div className="photo-gallery" aria-label="房源照片">
        <div
          className="photo-stage photo-stage-clickable"
          role="button"
          tabIndex={0}
          aria-label="放大查看房源照片"
          onClick={() => setIsPhotoOpen(true)}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              setIsPhotoOpen(true);
            }
          }}
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={images[activeImage]}
            alt={`${listing.title ?? "房源"}照片 ${activeImage + 1}`}
            loading="lazy"
          />

          {images.length > 1 && (
            <>
              <button
                className="gallery-arrow gallery-prev"
                type="button"
                aria-label="上一張照片"
                onClick={(event) => {
                  event.stopPropagation();
                  moveImage(-1);
                }}
              >
                ‹
              </button>

              <button
                className="gallery-arrow gallery-next"
                type="button"
                aria-label="下一張照片"
                onClick={(event) => {
                  event.stopPropagation();
                  moveImage(1);
                }}
              >
                ›
              </button>

              <span className="photo-count">
                {activeImage + 1} / {images.length}
              </span>
            </>
          )}
        </div>

        {images.length > 1 && (
          <div className="photo-thumbnails">
            {images.slice(0, 5).map((image, index) => (
              <button
                key={`${image}-${index}`}
                className={`thumbnail ${index === activeImage ? "thumbnail-active" : ""
                  }`}
                type="button"
                aria-label={`查看第 ${index + 1} 張照片`}
                aria-pressed={index === activeImage}
                onClick={() => setActiveImage(index)}
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={image} alt="" loading="lazy" />
              </button>
            ))}
          </div>
        )}
      </div>

      {isPhotoOpen && (
        <div
          className="photo-modal"
          role="dialog"
          aria-modal="true"
          aria-label="房源圖片預覽"
          onClick={() => setIsPhotoOpen(false)}
        >
          <div
            className="photo-modal-content"
            onClick={(event) => event.stopPropagation()}
          >
            <button
              className="photo-modal-close"
              type="button"
              aria-label="關閉圖片"
              onClick={() => setIsPhotoOpen(false)}
            >
              ×
            </button>

            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              className="photo-modal-image"
              src={images[activeImage]}
              alt={`${listing.title ?? "房源"}照片 ${activeImage + 1}`}
            />

            {images.length > 1 && (
              <>
                <button
                  className="photo-modal-arrow photo-modal-prev"
                  type="button"
                  aria-label="上一張圖片"
                  onClick={() => moveImage(-1)}
                >
                  ‹
                </button>

                <button
                  className="photo-modal-arrow photo-modal-next"
                  type="button"
                  aria-label="下一張圖片"
                  onClick={() => moveImage(1)}
                >
                  ›
                </button>

                <span className="photo-modal-count">
                  {activeImage + 1} / {images.length}
                </span>
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}

function EvidenceDetails({ listing }: { listing: ListingRecommendation }) {
  if (listing.evidence.length === 0) {
    return (
      <p className="analysis-note">
        目前尚無此房源的圖片分析資料；照片中未拍到不代表房屋沒有該設備。
      </p>
    );
  }

  return (
    <ul className="evidence-list">
      {listing.evidence.map((evidence) => (
        <li key={`${evidence.feature}-${evidence.status}`}>
          <span className="evidence-feature">{evidence.feature}</span>
          <span className={`evidence-state evidence-${evidence.status}`}>
            {evidenceLabels[evidence.status]}
          </span>
          {evidence.text_claim && (
            <span className="evidence-claim">刊登文字：{evidence.text_claim}</span>
          )}
          {evidence.explanation && (
            <span className="evidence-explanation">{evidence.explanation}</span>
          )}
        </li>
      ))}
    </ul>
  );
}

function ListingCard({
  listing,
  selectedRequirements,
}: {
  listing: ListingRecommendation;
  selectedRequirements: RequirementKey[];
}) {
  const rentComparison = listing.rent_comparison;
  const facilities = listing.facilities.slice(0, 8);

  return (
    <article className="listing-card">
      <div className="card-source-line">
        <span>591 刊登資料</span>
        {listing.upload_text && <span>刊登時間：{listing.upload_text}</span>}
      </div>

      <div className="listing-main">
        <ListingPhotos listing={listing} />

        <div className="listing-information">
          <div className="listing-title-row">
            <div>
              <p className="property-type">{listing.property_type ?? "房型待確認"}</p>
              <h2>{listing.title ?? "未提供刊登標題"}</h2>
            </div>
            <a
              className="mobile-source-link"
              href={listing.source_url}
              target="_blank"
              rel="noreferrer"
            >
              原始刊登
            </a>
          </div>

          <p className="listing-location">
            <span aria-hidden="true">⌖</span>
            {listing.address ?? listing.location ?? "完整地址請至原始刊登確認"}
          </p>

          <div className="property-facts">
            <div>
              <span>格局</span>
              <strong>{listing.layout_description ?? "刊登未提供"}</strong>
            </div>
            <div>
              <span>坪數</span>
              <strong>{listing.size_description ?? "刊登未提供"}</strong>
            </div>
            <div>
              <span>樓層</span>
              <strong>{listing.floor_description ?? "刊登未提供"}</strong>
            </div>
          </div>

          {facilities.length > 0 && (
            <div className="facility-row">
              <span className="section-label">提供設備</span>
              <div className="facility-tags">
                {facilities.map((facility) => (
                  <span key={facility}>{facility}</span>
                ))}
                {listing.facilities.length > facilities.length && (
                  <span>另有 {listing.facilities.length - facilities.length} 項</span>
                )}
              </div>
            </div>
          )}

          {(listing.pet_text || listing.cook_text || listing.rental_period) && (
            <div className="lease-row">
              {listing.rental_period && (
                <span>
                  <b>最短租期</b> {listing.rental_period}
                </span>
              )}
              {listing.pet_text && (
                <span>
                  <b>養寵物</b> {listing.pet_text}
                </span>
              )}
              {listing.cook_text && (
                <span>
                  <b>開伙</b> {listing.cook_text}
                </span>
              )}
            </div>
          )}

          {listing.identity_text && (
            <p className="identity-note">
              <b>身份要求</b> {listing.identity_text}
            </p>
          )}
        </div>

        <aside className="listing-aside">
          <div className="rent-block">
            <strong>{formatRent(listing.rent)}</strong>
            <span>{listing.rent === null ? "" : "元 / 月"}</span>
          </div>
          <div className="aside-divider" />
          <div className="rent-comparison">
            <span className="aside-heading">相似房源刊登租金</span>
            {rentComparison?.status === "available" &&
              rentComparison.median_rent !== null ? (
              <>
                <strong>
                  NT$ {rentComparison.median_rent.toLocaleString("zh-TW")}
                </strong>
                <small>
                  {rentComparison.group_description ?? "比較群組依刊登條件"}
                </small>
              </>
            ) : (
              <>
                <strong className="unavailable-value">資料尚不足</strong>
                <small>目前沒有足夠相似房源可供比較</small>
              </>
            )}
          </div>
          <div className="aside-divider" />
          <div className="score-summary">
            <span className="aside-heading">租得準參考</span>
            <strong>{scoreLabel(listing)}</strong>
            <small>不含租金評分；結果僅供看房參考</small>
          </div>
          {selectedRequirements.length > 0 && (
            <div className="requirement-match">
              <strong>
                符合 {listing.matched_requirements.length} / {selectedRequirements.length} 項需求
              </strong>
              {listing.unmet_requirements.length > 0 && (
                <small>刊登明確不符合 {listing.unmet_requirements.length} 項</small>
              )}
              {listing.unknown_requirements.length > 0 && (
                <small>{listing.unknown_requirements.length} 項刊登未提及</small>
              )}
              <div className="requirement-tags">
                {listing.matched_requirements.map((requirement) => (
                  <span key={requirement} className="requirement-tag-matched">
                    符合：{requirementLabels[requirement]}
                  </span>
                ))}
                {listing.unmet_requirements.map((requirement) => (
                  <span key={requirement} className="requirement-tag-unmet">
                    未符合：{requirementLabels[requirement]}
                  </span>
                ))}
                {listing.unknown_requirements.map((requirement) => (
                  <span key={requirement} className="requirement-tag-unknown">
                    待確認：{requirementLabels[requirement]}
                  </span>
                ))}
              </div>
            </div>
          )}
          <a
            className="source-button"
            href={listing.source_url}
            target="_blank"
            rel="noreferrer"
          >
            前往 591 查看
          </a>
        </aside>
      </div>

      {(listing.description ||
        listing.reasons.length > 0 ||
        listing.evidence.length > 0) && (
          <div className="listing-details">
            {listing.description && (
              <details>
                <summary>房屋介紹</summary>
                <p className="description-text">{listing.description}</p>
              </details>
            )}
            {(listing.reasons.length > 0 || listing.evidence.length > 0) && (
              <details>
                <summary>推薦原因與照片證據</summary>
                {listing.reasons.length > 0 && (
                  <ul className="reason-list">
                    {listing.reasons.map((reason) => (
                      <li key={reason}>{reason}</li>
                    ))}
                  </ul>
                )}
                <EvidenceDetails listing={listing} />
              </details>
            )}
          </div>
        )}
    </article>
  );
}

export default function HomePage() {
  const [searchInput, setSearchInput] = useState("");
  const [locationInput, setLocationInput] = useState("");
  const [propertyTypeInput, setPropertyTypeInput] = useState("");
  const [requirementsInput, setRequirementsInput] = useState<RequirementKey[]>([]);
  const [minRentInput, setMinRentInput] = useState("");
  const [maxRentInput, setMaxRentInput] = useState("");
  const [query, setQuery] = useState({
    search: "",
    location: "",
    propertyType: "",
    requirements: [] as RequirementKey[],
    minRent: "",
    maxRent: "",
  });
  const [result, setResult] = useState<RecommendationResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadListings = useCallback(async () => {
    const params = new URLSearchParams();
    if (query.search) params.set("search", query.search);
    if (query.location) params.set("location", query.location);
    if (query.propertyType) params.set("property_type", query.propertyType);
    query.requirements.forEach((requirement) =>
      params.append("requirements", requirement),
    );
    if (query.minRent) params.set("min_rent", query.minRent);
    if (query.maxRent) params.set("max_rent", query.maxRent);
    params.set("limit", "100");

    setLoading(true);
    setError(null);
    try {
      const response = await fetch(
        `${API_BASE_URL}/api/v1/recommendations?${params.toString()}`,
        { cache: "no-store" },
      );
      if (!response.ok) {
        const payload = (await response.json().catch(() => null)) as {
          detail?: string;
        } | null;
        throw new Error(
          payload?.detail ?? `房源服務回應錯誤（HTTP ${response.status}）`,
        );
      }
      setResult((await response.json()) as RecommendationResponse);
    } catch (requestError) {
      setResult(null);
      setError(
        requestError instanceof Error
          ? requestError.message
          : "無法連線至房源服務。",
      );
    } finally {
      setLoading(false);
    }
  }, [query]);

  useEffect(() => {
    void loadListings();
  }, [loadListings]);

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuery({
      search: searchInput.trim(),
      location: locationInput.trim(),
      propertyType: propertyTypeInput,
      requirements: requirementsInput,
      minRent: "",
      maxRent: "",
    });
    setMinRentInput("");
    setMaxRentInput("");
  }

  function submitRentFilter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuery((current) => ({
      ...current,
      minRent: minRentInput,
      maxRent: maxRentInput,
    }));
  }

  return (
    <main className="site-shell">
      <header className="site-header">
        <div className="header-inner">
          <a className="brand" href="/" aria-label="WOW 挖屋首頁">
            <img className="brand-logo" src="/wow-logo.svg" alt="WOW 挖屋" />
          </a>
          <nav className="main-nav" aria-label="主要導覽">
            <a className="nav-active" href="#房源清單">
              找房結果
            </a>
            <a href="#租屋條件">租屋條件</a>
          </nav>
        </div>
      </header>

      <div className="page-container">
        <div className="breadcrumb">
          <a href="/">首頁</a>
          <span>›</span>
          <span>租屋搜尋結果</span>
        </div>

        <section className="search-section" id="租屋條件">
          <div className="section-title">
            <div>
              <h1>租屋條件</h1>
            </div>
            <span className="section-hint">可調整條件重新搜尋；不會自行放寬需求</span>
          </div>
          <form className="search-form" onSubmit={submitSearch}>
            <label className="search-field">
              <span>關鍵字</span>
              <input
                value={searchInput}
                onChange={(event) => setSearchInput(event.target.value)}
                placeholder="捷運、採光、設備…"
              />
            </label>
            <label className="search-field">
              <span>地區</span>
              <select
                value={locationInput}
                onChange={(event) => setLocationInput(event.target.value)}
              >
                <option value="">全部地區</option>
                {taipeiDistricts.map((district) => (
                  <option key={district} value={district}>
                    {district}
                  </option>
                ))}
              </select>
            </label>
            <label className="search-field">
              <span>房型</span>
              <select
                value={propertyTypeInput}
                onChange={(event) => setPropertyTypeInput(event.target.value)}
              >
                {propertyTypes.map(([value, label]) => (
                  <option key={value || "all"} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <fieldset className="requirement-field">
              <legend>必要需求</legend>
              <div className="requirement-options">
                {requirementOptions.map(([value, label]) => (
                  <div key={value} className="requirement-option">
                    <label>
                      <input
                        type="checkbox"
                        checked={requirementsInput.includes(value)}
                        onChange={(event) => {
                          setRequirementsInput((current) =>
                            event.target.checked
                              ? [...current, value]
                              : current.filter((item) => item !== value),
                          );
                        }}
                      />
                      <span>{label}</span>
                    </label>
                  </div>
                ))}
              </div>
            </fieldset>
            <button className="search-button" type="submit">
              搜尋
            </button>
          </form>
        </section>

        {result?.data_mode === "demo" && (
          <div className="data-notice notice-demo" role="status">
            展示資料模式：目前房源為虛構測試資料，並非真實刊登。
          </div>
        )}
        {result?.data_mode === "crawler_export" && (
          <div className="data-notice" role="status">
            資料來源：爬蟲匯出的刊登資訊，請以原始刊登核對。
          </div>
        )}
        <section className="results-section" id="房源清單" aria-live="polite">
          <div className="results-toolbar">
            <div>
              <h2>{loading ? "正在載入房源" : `租屋搜尋結果（${result?.total_count ?? 0}）`}</h2>
            </div>
            <form className="rent-results-filter" onSubmit={submitRentFilter}>
              <span>結果後篩選月租</span>
              <label>
                <span className="visually-hidden">最低月租</span>
                <input
                  type="number"
                  min="0"
                  value={minRentInput}
                  onChange={(event) => setMinRentInput(event.target.value)}
                  placeholder="最低"
                />
              </label>
              <span className="rent-range-separator">至</span>
              <label>
                <span className="visually-hidden">最高月租</span>
                <input
                  type="number"
                  min="0"
                  value={maxRentInput}
                  onChange={(event) => setMaxRentInput(event.target.value)}
                  placeholder="最高"
                />
              </label>
              <button type="submit">套用</button>
            </form>
          </div>

          {loading && <p className="message">正在載入房源資料…</p>}
          {!loading && error && (
            <div className="message error-message" role="alert">
              <strong>房源載入失敗</strong>
              <span>{error}</span>
              <button className="retry-button" onClick={() => void loadListings()}>
                重試
              </button>
            </div>
          )}
          {!loading && !error && result?.items.length === 0 && (
            <p className="message">
              沒有符合條件的房源，請調整地區、房型或租金條件後再搜尋。
            </p>
          )}
          {!loading && !error && result && result.items.length > 0 && (
            <div className="listing-list">
              {result.items.map((listing) => (
                <ListingCard
                  key={listing.listing_id}
                  listing={listing}
                  selectedRequirements={result.selected_requirements}
                />
              ))}
            </div>
          )}
        </section>

      </div>
      <footer className="site-footer">
        <div>租得準｜協助租屋者整理條件與房源資料</div>
        <div>實際屋況、租約及費用，請以原始刊登與現場確認為準。</div>
      </footer>
    </main>
  );
}
