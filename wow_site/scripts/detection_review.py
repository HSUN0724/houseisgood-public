"""人工抽查偵測結果，產生可離線判讀的 HTML 與建議門檻。

用法（在 `wow_site/` 目錄執行）：

    # 1. 每類、每個信心區間抽 15 個框，輸出 data/review/<run>/index.html
    uv run python scripts/detection_review.py --run-name yolo26m_c025

    # 2. 用瀏覽器開啟 index.html，按「對／錯」，按「匯出 JSON」存成 decisions.json

    # 3. 依判讀結果產生建議門檻（可直接貼給 --project-conf）
    uv run python scripts/detection_review.py --summarize data/review/<run>/decisions.json

輸出的圖片與 HTML 只在開發機，`data/review/` 已列入 .gitignore。
判讀結果存在瀏覽器 localStorage，重新整理不會不見；換瀏覽器或清快取才會消失。
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text

from backend.config.settings import settings
from backend.detection.labels.house_zh import HOUSE_ZH
from backend.detection.mapping import DEFAULT_PROJECT_CONF
from backend.persistence.db.session import SessionLocal
from backend.persistence.storage.seaweedfs import create_seaweedfs_storage

BUCKETS = ((0.25, 0.4), (0.4, 0.5), (0.5, 0.6), (0.6, 0.8), (0.8, 1.01))

_SAMPLE = text(
    """
    WITH frames AS (
        SELECT d.storage_key,
               d.house_id,
               d.sort_order,
               det->>'label' AS label_en,
               (det->>'conf')::real AS conf,
               det->'box' AS box
        FROM wow.image_detection d
        CROSS JOIN LATERAL jsonb_array_elements(d.detections) AS det
        WHERE d.run_id = :run_id AND d.status = 'done'
    ),
    bucketed AS (
        SELECT *,
               width_bucket(conf, ARRAY[0.25, 0.4, 0.5, 0.6, 0.8, 1.01]) AS bucket
        FROM frames
        WHERE conf >= 0.25
    ),
    ranked AS (
        SELECT *,
               row_number() OVER (
                   PARTITION BY label_en, bucket ORDER BY md5(storage_key || conf::text)
               ) AS rn
        FROM bucketed
    )
    SELECT storage_key, house_id, sort_order, label_en, conf, box, bucket
    FROM ranked
    WHERE rn <= :per_bucket
    ORDER BY label_en, bucket, rn
    """
)


@dataclass(frozen=True, slots=True)
class Sample:
    key: str
    storage_key: str
    house_id: int
    sort_order: int
    label_en: str
    conf: float
    box: list[float]
    bucket: int

    @property
    def tag(self) -> str:
        return HOUSE_ZH.get(self.label_en, self.label_en)


def _bucket_label(index: int) -> str:
    low, high = BUCKETS[index - 1]
    return f"{low:.2f}–{high:.2f}" if high < 1 else f"{low:.2f}+"


def collect(session, run_id: str, per_bucket: int) -> list[Sample]:
    samples: list[Sample] = []
    for row in session.execute(_SAMPLE, {"run_id": run_id, "per_bucket": per_bucket}):
        samples.append(
            Sample(
                key=f"{row.storage_key}#{row.label_en}#{row.conf:.4f}#{row.box[0]:.0f}",
                storage_key=row.storage_key,
                house_id=int(row.house_id),
                sort_order=int(row.sort_order),
                label_en=row.label_en,
                conf=float(row.conf),
                box=[float(v) for v in row.box],
                bucket=int(row.bucket),
            )
        )
    return samples


def render(samples: list[Sample], out_dir: Path, max_width: int) -> None:
    from PIL import Image, ImageDraw

    storage = create_seaweedfs_storage(settings)
    images_dir = out_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    cache: dict[str, str] = {}
    for index, sample in enumerate(samples, start=1):
        name = f"{index:04d}_{sample.label_en.replace(' ', '-')}_{sample.conf:.2f}.jpg"
        target = images_dir / name
        if not target.exists():
            with Image.open(io.BytesIO(storage.get(sample.storage_key))) as img:
                img = img.convert("RGB")
                scale = min(1.0, max_width / img.width)
                if scale < 1.0:
                    img = img.resize((int(img.width * scale), int(img.height * scale)))
                draw = ImageDraw.Draw(img)
                x1, y1, x2, y2 = (v * scale for v in sample.box)
                draw.rectangle([x1, y1, x2, y2], outline="red", width=3)
                draw.text(
                    (x1 + 4, max(y1 - 14, 0)),
                    f"{sample.label_en} {sample.conf:.2f}",
                    fill="red",
                )
                img.save(target, quality=80)
        cache[sample.key] = f"images/{name}"

    payload = [
        {
            "id": index,
            "key": sample.key,
            "image": cache[sample.key],
            "label": sample.label_en,
            "tag": sample.tag,
            "conf": round(sample.conf, 4),
            "bucket": sample.bucket,
            "bucket_label": _bucket_label(sample.bucket),
            "house_id": sample.house_id,
            "sort_order": sample.sort_order,
        }
        for index, sample in enumerate(samples, start=1)
    ]
    (out_dir / "samples.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (out_dir / "index.html").write_text(
        _HTML.replace("__SAMPLES__", json.dumps(payload, ensure_ascii=False)),
        encoding="utf-8",
    )


def summarize(path: Path, target: float) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    stats: dict[str, dict[int, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for item in data:
        verdict = item.get("verdict")
        if verdict not in ("correct", "wrong"):
            continue
        stats[item["label"]][int(item["bucket"])][0 if verdict == "correct" else 1] += 1

    suggested: dict[str, float] = {}
    print(f"{'label':18s} {'bucket':10s} {'correct':>7s} {'wrong':>5s} {'precision':>9s}")
    for label in sorted(stats):
        rows = []
        for bucket in sorted(stats[label]):
            correct, wrong = stats[label][bucket]
            total = correct + wrong
            precision = correct / total if total else 0.0
            rows.append((bucket, precision, total))
            print(
                f"{label:18s} {_bucket_label(bucket):10s} {correct:7d} {wrong:5d} "
                f"{precision:9.2f}"
            )
        # 從最低的可用門檻往上找：所有更高區間都達標的最低起點。
        chosen = None
        for bucket, precision, total in rows:
            if total < 5:
                continue
            higher = [p for b, p, t in rows if b >= bucket and t >= 5]
            if higher and min(higher) >= target:
                chosen = BUCKETS[bucket - 1][0]
                break
        if chosen is None:
            chosen = DEFAULT_PROJECT_CONF
            print(f"{label:18s} → 樣本不足或未達標，暫用 {chosen:.2f}")
        else:
            print(f"{label:18s} → 建議 {chosen:.2f}")
        suggested[label] = chosen

    print("\n--project-conf")
    print(json.dumps(suggested, ensure_ascii=False))
    return 0


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="人工抽查偵測結果")
    parser.add_argument("--run-name")
    parser.add_argument("--per-bucket", type=int, default=15)
    parser.add_argument("--max-width", type=int, default=640)
    parser.add_argument("--out", help="輸出目錄，預設 data/review/<run>")
    parser.add_argument("--summarize", help="讀取 decisions.json 並輸出建議門檻")
    parser.add_argument("--target", type=float, default=0.9, help="目標精確率")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.summarize:
        return summarize(Path(args.summarize), args.target)
    if not args.run_name:
        print("錯誤：需要 --run-name（或 --summarize）", file=sys.stderr)
        return 2

    with SessionLocal() as session:
        samples = collect(session, args.run_name, args.per_bucket)
    if not samples:
        print("沒有可抽查的偵測結果")
        return 0

    out_dir = Path(args.out) if args.out else Path("data/review") / args.run_name
    out_dir.mkdir(parents=True, exist_ok=True)
    render(samples, out_dir, args.max_width)
    print(f"已產生 {len(samples)} 個樣本：{out_dir / 'index.html'}")
    print("用瀏覽器開啟後按「對／錯」，再按「匯出 JSON」。")
    return 0


_HTML = """<!doctype html>
<html lang="zh-Hant">
<meta charset="utf-8">
<title>偵測抽查</title>
<style>
 body { font-family: system-ui, sans-serif; margin: 0; background: #111; color: #eee; }
 header { position: sticky; top: 0; background: #1b1b1b; padding: 10px 16px;
          display: flex; gap: 12px; align-items: center; flex-wrap: wrap; z-index: 9; }
 select, button { font-size: 14px; padding: 6px 10px; border-radius: 6px;
                  border: 1px solid #444; background: #222; color: #eee; }
 button:hover { background: #333; }
 .stat { font-size: 13px; color: #9ad; }
 main { display: grid; gap: 12px; padding: 16px;
        grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); }
 .card { background: #1b1b1b; border-radius: 10px; overflow: hidden; }
 .card img { width: 100%; display: block; }
 .meta { padding: 8px 10px; display: flex; justify-content: space-between;
         align-items: center; font-size: 13px; }
 .actions { display: flex; gap: 6px; padding: 0 10px 10px; }
 .actions button { flex: 1; }
 .ok { background: #14532d !important; border-color: #16a34a !important; }
 .bad { background: #5b1515 !important; border-color: #dc2626 !important; }
</style>
<header>
  <strong>偵測抽查</strong>
  <label>類別 <select id="filter"><option value="">全部</option></select></label>
  <span class="stat" id="stat"></span>
  <button id="export">匯出 JSON</button>
</header>
<main id="grid"></main>
<script>
const SAMPLES = __SAMPLES__;
const STORE = "detection-review-" + location.pathname;
const state = JSON.parse(localStorage.getItem(STORE) || "{}");

const filter = document.getElementById("filter");
[...new Set(SAMPLES.map(s => s.label))].sort().forEach(label => {
  const opt = document.createElement("option");
  opt.value = label; opt.textContent = label; filter.appendChild(opt);
});

function save() { localStorage.setItem(STORE, JSON.stringify(state)); renderStat(); }
function renderStat() {
  const done = Object.values(state).filter(v => v === "correct" || v === "wrong").length;
  const ok = Object.values(state).filter(v => v === "correct").length;
  document.getElementById("stat").textContent =
    `已判讀 ${done}/${SAMPLES.length}，正確 ${ok}`;
}

function card(s) {
  const el = document.createElement("div");
  el.className = "card";
  el.dataset.label = s.label;
  el.innerHTML = `
    <img src="${s.image}" loading="lazy">
    <div class="meta"><span>${s.label} → ${s.tag}</span>
      <span>${s.conf.toFixed(2)}（${s.bucket_label}）</span></div>
    <div class="meta"><span>house ${s.house_id} #${s.sort_order}</span></div>
    <div class="actions">
      <button data-v="correct">對</button>
      <button data-v="wrong">錯</button>
      <button data-v="skip">略過</button>
    </div>`;
  el.querySelectorAll("button").forEach(btn => {
    btn.onclick = () => {
      state[s.key] = btn.dataset.v;
      save();
      el.querySelectorAll("button").forEach(b => b.className = "");
      btn.className = btn.dataset.v === "correct" ? "ok"
                     : btn.dataset.v === "wrong" ? "bad" : "";
    };
  });
  const prev = state[s.key];
  if (prev) {
    const btn = el.querySelector(`button[data-v="${prev}"]`);
    if (btn) btn.className = prev === "correct" ? "ok" : prev === "wrong" ? "bad" : "";
  }
  return el;
}

function render() {
  const grid = document.getElementById("grid");
  grid.innerHTML = "";
  SAMPLES.filter(s => !filter.value || s.label === filter.value).forEach(s => grid.appendChild(card(s)));
  renderStat();
}
filter.onchange = render;

document.getElementById("export").onclick = () => {
  const rows = SAMPLES.map(s => ({...s, verdict: state[s.key] || null}));
  const blob = new Blob([JSON.stringify(rows, null, 1)], {type: "application/json"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "decisions.json";
  a.click();
};

render();
</script>
</html>
"""


if __name__ == "__main__":
    raise SystemExit(main())
