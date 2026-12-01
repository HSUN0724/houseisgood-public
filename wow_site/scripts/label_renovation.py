"""裝潢等級／屋況人工標註工具（供訓練 SigLIP 2／DINOv2 分類器）。

用法（在 wow_site/ 下）：
    uv run python scripts/label_renovation.py --labeler hsun
    uv run python scripts/label_renovation.py --labeler hsun --size 500 --resample

開啟 http://127.0.0.1:8765 即可標註，全程可用鍵盤：
    1 / 2 / 3 / 0   裝潢：簡易／中等／高階／無法判斷
    Q / W / E / R   屋況：良好／普通／待改善／無法判斷
    Space / Enter   存檔並跳下一間        ← / →   上一間／下一間

第一次執行會依「租金區間 × 房型」平均抽樣並存成 sample.json，之後沿用同一份，
重抽請加 --resample（已標註的結果不受影響）。每間顯示的照片與訓練、批次推估
送進模型的是同一批（scripts/renovation_photos.py 的 pick_photos）。

標註結果逐筆附加到 output/renovation_labels/labels-<labeler>.jsonl，
同一間標多次以最後一筆為準。
"""

import argparse
import datetime
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import Text, func, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from renovation_photos import photo_urls, pick_photos

from backend.models.source import Feature, Listing, SourceListing
from backend.persistence.db.session import SessionLocal
from backend.schemas.search import KIND_LABELS, MAX_RENT, MIN_RENT

LABEL_DIR = Path("output/renovation_labels")
SAMPLE_PATH = LABEL_DIR / "sample.json"
RENT_BANDS = ((0, 8000), (8000, 12000), (12000, 18000), (18000, 30000), (30000, 60000), (60000, None))
TIERS = ("basic", "standard", "premium", "unknown")
CONDITIONS = ("good", "fair", "poor", "unknown")


def build_sample(size: int, photos: int) -> list[dict]:
    """依租金區間 × 房型平均抽樣；md5 排序讓同一份資料庫每次抽到一樣的房源。"""
    strata = [(band, kind) for band in RENT_BANDS for kind in KIND_LABELS]
    per_stratum = -(-size // len(strata))
    base = (
        select(Listing, Feature)
        .join(
            SourceListing,
            SourceListing.source_listing_id == Listing.fk_source_listing_id,
        )
        .join(Feature, Feature.source_listing_fk == SourceListing.id)
        .where(
            Listing.rent >= MIN_RENT,
            Listing.rent <= MAX_RENT,
            SourceListing.is_active.is_(True),
            # 照片太少多半只有外觀或格局圖，標不出等級。
            func.cardinality(Listing.images) >= 4,
        )
        .order_by(func.md5(Listing.id.cast(Text)))
    )
    picked: dict[int, dict] = {}

    def add(rows) -> None:
        for listing, feature in rows:
            picked[listing.id] = {
                "listing_id": listing.id,
                "title": listing.title,
                "district": feature.district,
                "kind": KIND_LABELS.get(listing.kind, str(listing.kind)),
                "rent": listing.rent,
                "source_url": listing.source_url,
                "photos": [
                    {"position": position, "url": url}
                    for position, url in pick_photos(photo_urls(listing), photos)
                ],
            }

    with SessionLocal() as db:
        for (low, high), kind in strata:
            stmt = base.where(Listing.kind == kind, Listing.rent >= low)
            if high:
                stmt = stmt.where(Listing.rent < high)
            add(db.execute(stmt.limit(per_stratum)))
        # 高租金雅房等組合本來就少，不足的名額從其餘房源補齊。
        if len(picked) < size:
            add(db.execute(base.where(Listing.id.not_in(picked)).limit(size - len(picked))))
    # 打散順序，避免連續標同一個租金區間而不自覺放寬或收緊標準。
    sample = sorted(
        picked.values(),
        key=lambda item: hashlib.md5(f"order-{item['listing_id']}".encode()).hexdigest(),
    )
    return sample[:size]


def load_labels(path: Path) -> dict[int, dict]:
    if not path.exists():
        return {}
    labels: dict[int, dict] = {}
    with path.open(encoding="utf-8") as file:
        for line in file:
            if line.strip():
                record = json.loads(line)
                labels[record["listing_id"]] = record
    return labels


class LabelIn(BaseModel):
    listing_id: int
    tier: str
    condition: str


def create_app(sample: list[dict], labels_path: Path, labeler: str) -> FastAPI:
    app = FastAPI()
    sample_ids = {item["listing_id"] for item in sample}

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return PAGE

    @app.get("/api/items")
    def items() -> dict:
        labels = load_labels(labels_path)
        return {
            "labeler": labeler,
            "items": [
                {**item, "label": labels.get(item["listing_id"])} for item in sample
            ],
        }

    @app.post("/api/label")
    def save(label: LabelIn) -> dict:
        if (
            label.listing_id not in sample_ids
            or label.tier not in TIERS
            or label.condition not in CONDITIONS
        ):
            return {"ok": False}
        record = {
            **label.model_dump(),
            "labeler": labeler,
            "labeled_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        with labels_path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
        return {"ok": True}

    @app.get("/api/stats")
    def stats() -> dict:
        counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for record in load_labels(labels_path).values():
            counts["tier"][record["tier"]] += 1
            counts["condition"][record["condition"]] += 1
        return counts

    return app


PAGE = """<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>裝潢標註</title>
<style>
  :root { --bg:#f6f5f2; --panel:#fff; --text:#1f1f1f; --muted:#6b6b6b; --line:#e2e0db;
          --accent:#2f6f4f; --on:#2f6f4f; --onText:#fff; }
  @media (prefers-color-scheme: dark) {
    :root { --bg:#161616; --panel:#1f1f1f; --text:#ececec; --muted:#9a9a9a; --line:#333;
            --accent:#7cc39c; --on:#7cc39c; --onText:#111; }
  }
  * { box-sizing:border-box; }
  body { margin:0; font-family:system-ui,"Noto Sans TC",sans-serif; background:var(--bg); color:var(--text); }
  header { display:flex; gap:16px; align-items:baseline; flex-wrap:wrap; padding:12px 16px;
           border-bottom:1px solid var(--line); background:var(--panel); position:sticky; top:0; z-index:2; }
  header h1 { font-size:18px; margin:0; }
  header .meta { color:var(--muted); font-size:14px; }
  header .progress { margin-left:auto; font-variant-numeric:tabular-nums; font-size:14px; }
  main { display:grid; grid-template-columns:1fr 280px; gap:16px; padding:16px; }
  @media (max-width: 900px) { main { grid-template-columns:1fr; } }
  .grid { display:grid; grid-template-columns:repeat(3, 1fr); gap:8px; }
  @media (max-width: 600px) { .grid { grid-template-columns:repeat(2, 1fr); } }
  .grid img { width:100%; aspect-ratio:4/3; object-fit:cover; border-radius:6px; cursor:zoom-in;
              background:var(--line); display:block; }
  aside { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:14px; align-self:start;
          position:sticky; top:70px; }
  aside h2 { font-size:14px; margin:12px 0 6px; color:var(--muted); font-weight:600; }
  aside h2:first-child { margin-top:0; }
  .opts { display:grid; grid-template-columns:1fr 1fr; gap:6px; }
  .opts button { padding:8px 6px; border:1px solid var(--line); border-radius:6px; background:transparent;
                 color:var(--text); font-size:14px; cursor:pointer; text-align:left; }
  .opts button kbd { font-family:ui-monospace,monospace; color:var(--muted); margin-right:6px; }
  .opts button.on { background:var(--on); color:var(--onText); border-color:var(--on); }
  .opts button.on kbd { color:var(--onText); }
  .nav { display:flex; gap:6px; margin-top:14px; }
  .nav button { flex:1; padding:9px; border-radius:6px; border:1px solid var(--line); background:transparent;
                color:var(--text); cursor:pointer; font-size:14px; }
  .nav button.primary { background:var(--accent); color:var(--onText); border-color:var(--accent); }
  .status { font-size:13px; color:var(--muted); margin-top:8px; min-height:1.2em; }
  details { margin-top:14px; font-size:13px; color:var(--muted); }
  details li { margin:4px 0; }
  a { color:var(--accent); }
  #lightbox { position:fixed; inset:0; background:rgba(0,0,0,.88); display:none; align-items:center;
              justify-content:center; z-index:5; cursor:zoom-out; }
  #lightbox img { max-width:96vw; max-height:94vh; }
</style>
</head>
<body>
<header>
  <h1 id="title">載入中…</h1>
  <span class="meta" id="meta"></span>
  <span class="progress" id="progress"></span>
</header>
<main>
  <section class="grid" id="photos"></section>
  <aside>
    <h2>裝潢等級</h2>
    <div class="opts" id="tier"></div>
    <h2>屋況</h2>
    <div class="opts" id="condition"></div>
    <div class="nav">
      <button id="prev">← 上一間</button>
      <button id="save" class="primary">存檔 ⏎</button>
      <button id="next">下一間 →</button>
    </div>
    <div class="status" id="status"></div>
    <details>
      <summary>判斷標準</summary>
      <ul>
        <li><b>簡易</b>：舊式磁磚、窗型冷氣、塑膠天花板、零散或沒有家具</li>
        <li><b>中等</b>：新整理過、白牆、成套家具、普通系統櫃</li>
        <li><b>高階</b>：木作牆、間接照明、造型天花板、整體有設計感</li>
        <li><b>待改善</b>：看得到壁癌、水漬、霉斑、破損</li>
        <li>照片多為外觀、格局圖或看不清楚 → 無法判斷</li>
      </ul>
    </details>
  </aside>
</main>
<div id="lightbox"><img alt=""></div>
<script>
const TIERS = [["basic","1","簡易"],["standard","2","中等"],["premium","3","高階"],["unknown","0","無法判斷"]];
const CONDS = [["good","q","良好"],["fair","w","普通"],["poor","e","待改善"],["unknown","r","無法判斷"]];
let items = [], index = 0, pick = {tier:null, condition:null};

function renderOptions(id, options, field) {
  const box = document.getElementById(id);
  box.innerHTML = "";
  for (const [value, key, label] of options) {
    const button = document.createElement("button");
    button.innerHTML = `<kbd>${key.toUpperCase()}</kbd>${label}`;
    button.className = pick[field] === value ? "on" : "";
    button.onclick = () => { pick[field] = value; render(); };
    box.appendChild(button);
  }
}

function render() {
  const item = items[index];
  const done = items.filter(i => i.label).length;
  document.getElementById("progress").textContent = `第 ${index + 1} / ${items.length} 間｜已標 ${done}`;
  document.getElementById("title").textContent = `#${item.listing_id} ${item.title || ""}`;
  document.getElementById("meta").innerHTML =
    `${item.district}・${item.kind}・月租 ${item.rent?.toLocaleString() ?? "?"}` +
    (item.source_url ? `・<a href="${item.source_url}" target="_blank" rel="noopener">591 原頁</a>` : "");
  const photos = document.getElementById("photos");
  if (photos.dataset.id !== String(item.listing_id)) {
    photos.dataset.id = item.listing_id;
    photos.innerHTML = "";
    for (const photo of item.photos) {
      const img = document.createElement("img");
      img.src = photo.url; img.loading = "eager"; img.alt = `照片 ${photo.position}`;
      img.onclick = () => openLightbox(photo.url);
      photos.appendChild(img);
    }
    // 預載下一間，切換時不用等圖。
    for (const photo of items[index + 1]?.photos || []) new Image().src = photo.url;
  }
  renderOptions("tier", TIERS, "tier");
  renderOptions("condition", CONDS, "condition");
}

function go(to) {
  index = Math.max(0, Math.min(items.length - 1, to));
  const label = items[index].label;
  pick = {tier: label?.tier ?? null, condition: label?.condition ?? null};
  document.getElementById("status").textContent = label ? "已標註，可修改後重新存檔" : "";
  render();
}

async function save() {
  const status = document.getElementById("status");
  if (!pick.tier || !pick.condition) { status.textContent = "裝潢等級和屋況都要選"; return; }
  const item = items[index];
  const response = await fetch("/api/label", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({listing_id: item.listing_id, ...pick}),
  });
  if (!(await response.json()).ok) { status.textContent = "存檔失敗"; return; }
  item.label = {...pick};
  const next = items.findIndex((i, n) => n > index && !i.label);
  go(next === -1 ? index + 1 : next);
}

function openLightbox(url) {
  const box = document.getElementById("lightbox");
  box.querySelector("img").src = url; box.style.display = "flex";
}
document.getElementById("lightbox").onclick = e => e.currentTarget.style.display = "none";
document.getElementById("prev").onclick = () => go(index - 1);
document.getElementById("next").onclick = () => go(index + 1);
document.getElementById("save").onclick = save;

document.addEventListener("keydown", e => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const key = e.key.toLowerCase();
  const tier = TIERS.find(t => t[1] === key), cond = CONDS.find(c => c[1] === key);
  if (tier) { pick.tier = tier[0]; render(); }
  else if (cond) { pick.condition = cond[0]; render(); }
  else if (key === " " || key === "enter") { e.preventDefault(); save(); }
  else if (key === "arrowleft") go(index - 1);
  else if (key === "arrowright") go(index + 1);
  else if (key === "escape") document.getElementById("lightbox").style.display = "none";
});

fetch("/api/items").then(r => r.json()).then(data => {
  items = data.items;
  const first = items.findIndex(i => !i.label);
  go(first === -1 ? 0 : first);
});
</script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labeler", required=True, help="標註者名稱，結果存成 labels-<labeler>.jsonl")
    parser.add_argument("--size", type=int, default=300, help="抽樣間數")
    parser.add_argument("--photos", type=int, default=6, help="每間顯示幾張照片")
    parser.add_argument("--resample", action="store_true", help="重新抽樣（已標註結果保留）")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    LABEL_DIR.mkdir(parents=True, exist_ok=True)
    if args.resample or not SAMPLE_PATH.exists():
        sample = build_sample(args.size, args.photos)
        SAMPLE_PATH.write_text(json.dumps(sample, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"抽樣 {len(sample)} 間 → {SAMPLE_PATH}")
    else:
        sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
        print(f"沿用 {SAMPLE_PATH}（{len(sample)} 間）")

    import uvicorn

    labels_path = LABEL_DIR / f"labels-{args.labeler}.jsonl"
    print(f"標註結果寫入 {labels_path}")
    print(f"開啟 http://127.0.0.1:{args.port}")
    uvicorn.run(create_app(sample, labels_path, args.labeler), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
