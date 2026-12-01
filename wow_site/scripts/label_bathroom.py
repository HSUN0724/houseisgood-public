"""浴室乾濕分離人工標註工具（逐張照片）。

用法（在 wow_site/ 下）：
    uv run python scripts/label_bathroom.py --labeler hsun
    uv run python scripts/label_bathroom.py --labeler hsun --size 500 --resample

開啟 http://127.0.0.1:8766 即可標註，按一個鍵就存檔並跳下一張：
    1  乾濕分離（硬體隔間：玻璃隔間、淋浴拉門、獨立淋浴間）
    2  簡易乾濕分離（浴簾）
    3  沒有隔開
    0  不是浴室／看不清楚
    ← / →  上一張／下一張

候選照片取自 YOLO 家具偵測（`app.image_detections`）偵測到馬桶或浴缸的照片；
遠處照到馬桶的客廳、臥室照片也會混進來，所以要標「不是浴室」。每間房源只抽
一張，避免同一間浴室重複出現。結果逐筆附加到
output/bathroom_labels/labels-<labeler>.jsonl，同一張標多次以最後一筆為準。
"""

import argparse
import datetime
import json
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import Text, func, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.models.analytics import ListingImageDetection
from backend.models.source import Listing, SourceListing
from backend.persistence.db.session import SessionLocal
from backend.schemas.search import KIND_LABELS, MAX_RENT, MIN_RENT
from backend.services.listing_service import image_url

LABEL_DIR = Path("output/bathroom_labels")
SAMPLE_PATH = LABEL_DIR / "sample.json"
LABELS = ("hard", "curtain", "none", "not_bathroom")
BATHROOM_HINTS = ("toilet", "bathtub")


def build_sample(size: int) -> list[dict]:
    """每間房源取信心最高的一張候選照片，再依 md5 打散抽樣（同一份資料庫結果固定）。"""
    best = (
        select(
            ListingImageDetection.listing_id,
            ListingImageDetection.position,
            func.row_number()
            .over(
                partition_by=ListingImageDetection.listing_id,
                order_by=ListingImageDetection.confidence.desc(),
            )
            .label("rank"),
        )
        .where(
            ListingImageDetection.label.in_(BATHROOM_HINTS),
            ListingImageDetection.confidence >= 0.35,
        )
        .subquery()
    )
    stmt = (
        select(Listing, best.c.position)
        .join(best, best.c.listing_id == Listing.id)
        .join(
            SourceListing,
            SourceListing.source_listing_id == Listing.fk_source_listing_id,
        )
        .where(
            best.c.rank == 1,
            SourceListing.is_active.is_(True),
            Listing.rent >= MIN_RENT,
            Listing.rent <= MAX_RENT,
        )
        .order_by(func.md5(Listing.id.cast(Text)))
        .limit(size)
    )
    with SessionLocal() as db:
        return [
            {
                "key": f"{listing.id}-{position}",
                "listing_id": listing.id,
                "position": position,
                "url": image_url(listing.fk_source_listing_id, position),
                "title": listing.title,
                "kind": KIND_LABELS.get(listing.kind, str(listing.kind)),
                "rent": listing.rent,
                "source_url": listing.source_url,
            }
            for listing, position in db.execute(stmt)
        ]


def load_labels(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    labels: dict[str, dict] = {}
    with path.open(encoding="utf-8") as file:
        for line in file:
            if line.strip():
                record = json.loads(line)
                labels[record["key"]] = record
    return labels


class LabelIn(BaseModel):
    key: str
    label: str


def create_app(sample: list[dict], labels_path: Path, labeler: str) -> FastAPI:
    app = FastAPI()
    by_key = {item["key"]: item for item in sample}

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return PAGE

    @app.get("/api/items")
    def items() -> dict:
        labels = load_labels(labels_path)
        return {
            "items": [
                {**item, "label": labels.get(item["key"], {}).get("label")} for item in sample
            ]
        }

    @app.post("/api/label")
    def save(label: LabelIn) -> dict:
        item = by_key.get(label.key)
        if item is None or label.label not in LABELS:
            return {"ok": False}
        record = {
            "key": label.key,
            "listing_id": item["listing_id"],
            "position": item["position"],
            "url": item["url"],
            "label": label.label,
            "labeler": labeler,
            "labeled_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        with labels_path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
        return {"ok": True}

    return app


PAGE = """<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>浴室標註</title>
<style>
  :root { --bg:#f6f5f2; --panel:#fff; --text:#1f1f1f; --muted:#6b6b6b; --line:#e2e0db;
          --on:#2f6f4f; --onText:#fff; }
  @media (prefers-color-scheme: dark) {
    :root { --bg:#161616; --panel:#1f1f1f; --text:#ececec; --muted:#9a9a9a; --line:#333;
            --on:#7cc39c; --onText:#111; }
  }
  * { box-sizing:border-box; }
  body { margin:0; font-family:system-ui,"Noto Sans TC",sans-serif; background:var(--bg); color:var(--text); }
  header { display:flex; gap:16px; align-items:baseline; flex-wrap:wrap; padding:12px 16px;
           border-bottom:1px solid var(--line); background:var(--panel); }
  header .meta { color:var(--muted); font-size:14px; }
  header .progress { margin-left:auto; font-variant-numeric:tabular-nums; font-size:14px; }
  main { display:grid; grid-template-columns:1fr 300px; gap:16px; padding:16px; }
  @media (max-width: 900px) { main { grid-template-columns:1fr; } }
  .photo { background:var(--panel); border:1px solid var(--line); border-radius:8px; display:flex;
           align-items:center; justify-content:center; min-height:60vh; }
  .photo img { max-width:100%; max-height:78vh; display:block; }
  aside { background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:14px; align-self:start; }
  .opts { display:grid; gap:8px; }
  .opts button { padding:12px 10px; border:1px solid var(--line); border-radius:6px; background:transparent;
                 color:var(--text); font-size:15px; cursor:pointer; text-align:left; }
  .opts button kbd { font-family:ui-monospace,monospace; color:var(--muted); margin-right:8px; }
  .opts button small { display:block; color:var(--muted); font-size:12px; margin-top:2px; }
  .opts button.on { background:var(--on); color:var(--onText); border-color:var(--on); }
  .opts button.on kbd, .opts button.on small { color:var(--onText); }
  .nav { display:flex; gap:6px; margin-top:14px; }
  .nav button { flex:1; padding:9px; border-radius:6px; border:1px solid var(--line); background:transparent;
                color:var(--text); cursor:pointer; }
  .status { font-size:13px; color:var(--muted); margin-top:8px; min-height:1.2em; }
  a { color:var(--on); }
</style>
</head>
<body>
<header>
  <strong id="title">載入中…</strong>
  <span class="meta" id="meta"></span>
  <span class="progress" id="progress"></span>
</header>
<main>
  <section class="photo"><img id="photo" alt="浴室照片"></section>
  <aside>
    <div class="opts" id="opts"></div>
    <div class="nav">
      <button id="prev">← 上一張</button>
      <button id="next">下一張 →</button>
    </div>
    <div class="status" id="status"></div>
  </aside>
</main>
<script>
const OPTIONS = [
  ["hard", "1", "乾濕分離", "玻璃隔間、淋浴拉門、獨立淋浴間"],
  ["curtain", "2", "簡易乾濕分離", "浴簾"],
  ["none", "3", "沒有隔開", "淋浴區與馬桶、洗手台之間沒有隔開"],
  ["not_bathroom", "0", "不是浴室／看不清楚", "客廳、臥室，或照片看不出淋浴區"],
];
let items = [], index = 0;

function render() {
  const item = items[index];
  const done = items.filter(i => i.label).length;
  document.getElementById("progress").textContent = `第 ${index + 1} / ${items.length} 張｜已標 ${done}`;
  document.getElementById("title").textContent = `#${item.listing_id}・照片 ${item.position}`;
  document.getElementById("meta").innerHTML =
    `${item.kind}・月租 ${item.rent?.toLocaleString() ?? "?"}` +
    (item.source_url ? `・<a href="${item.source_url}" target="_blank" rel="noopener">591 原頁</a>` : "");
  document.getElementById("photo").src = item.url;
  for (const next of items.slice(index + 1, index + 4)) new Image().src = next.url;
  const box = document.getElementById("opts");
  box.innerHTML = "";
  for (const [value, key, label, hint] of OPTIONS) {
    const button = document.createElement("button");
    button.innerHTML = `<kbd>${key}</kbd>${label}<small>${hint}</small>`;
    button.className = item.label === value ? "on" : "";
    button.onclick = () => save(value);
    box.appendChild(button);
  }
}

function go(to) {
  index = Math.max(0, Math.min(items.length - 1, to));
  document.getElementById("status").textContent = items[index].label ? "已標註，可直接改選" : "";
  render();
}

async function save(value) {
  const item = items[index];
  const response = await fetch("/api/label", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({key: item.key, label: value}),
  });
  if (!(await response.json()).ok) { document.getElementById("status").textContent = "存檔失敗"; return; }
  item.label = value;
  const next = items.findIndex((i, n) => n > index && !i.label);
  go(next === -1 ? Math.min(index + 1, items.length - 1) : next);
}

document.getElementById("prev").onclick = () => go(index - 1);
document.getElementById("next").onclick = () => go(index + 1);
document.addEventListener("keydown", e => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const option = OPTIONS.find(o => o[1] === e.key);
  if (option) save(option[0]);
  else if (e.key === "ArrowLeft") go(index - 1);
  else if (e.key === "ArrowRight") go(index + 1);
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
    parser.add_argument("--size", type=int, default=300, help="抽樣張數")
    parser.add_argument("--resample", action="store_true", help="重新抽樣（已標註結果保留）")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()

    LABEL_DIR.mkdir(parents=True, exist_ok=True)
    if args.resample or not SAMPLE_PATH.exists():
        sample = build_sample(args.size)
        SAMPLE_PATH.write_text(json.dumps(sample, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"抽樣 {len(sample)} 張 → {SAMPLE_PATH}")
    else:
        sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
        print(f"沿用 {SAMPLE_PATH}（{len(sample)} 張）")

    import uvicorn

    labels_path = LABEL_DIR / f"labels-{args.labeler}.jsonl"
    print(f"標註結果寫入 {labels_path}")
    print(f"開啟 http://127.0.0.1:{args.port}")
    uvicorn.run(create_app(sample, labels_path, args.labeler), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
