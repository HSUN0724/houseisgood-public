"""訓練浴室乾濕分離分類器：逐張照片的向量（SigLIP 2／DINOv2）+ 邏輯迴歸。

用法（在 wow_site/ 下，先 `uv sync --extra vlm`，並用 label_bathroom.py 標註）：
    uv run python scripts/train_bathroom.py
    uv run python scripts/train_bathroom.py --backbone dinov2-large

與裝潢等級不同，這裡逐張分類（浴室特徵只在一張照片上，平均會被其他照片稀釋）。
三個類別：

* `hard`：乾濕分離（玻璃隔間、淋浴拉門、獨立淋浴間）
* `other`：浴室但沒有硬體隔間（「沒有隔開」與「浴簾」合併；浴簾樣本太少，
  暫不單獨分類）
* `not_bathroom`：不是浴室或看不清楚，用來濾掉遠處照到馬桶的客廳、臥室照片

5 折交叉驗證後報告整體準確率，以及篩選真正在意的「判為乾濕分離的照片有多少
是對的（精確率）／乾濕分離的照片找回多少（召回率）」在不同門檻下的取捨。
最後用全部標註重新訓練，存到 output/bathroom_models/<backbone>.joblib。
"""

import argparse
import json
import sys
import warnings
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from renovation_photos import fetch_image
from train_renovation import BACKBONES, Backbone, make_classifier

LABEL_DIR = Path("output/bathroom_labels")
MODEL_DIR = Path("output/bathroom_models")
CLASSES = ("hard", "other", "not_bathroom")
MERGE = {"hard": "hard", "none": "other", "curtain": "other", "not_bathroom": "not_bathroom"}
NAMES = {"hard": "乾濕分離", "other": "沒有硬體隔間", "not_bathroom": "不是浴室"}
THRESHOLDS = (0.0, 0.5, 0.6, 0.7, 0.8)


def load_labels() -> dict[str, dict]:
    """合併所有 labels-*.jsonl；同一位標註者以最後一筆為準，不同人答案衝突就捨棄。"""
    by_labeler: dict[str, dict[str, dict]] = {}
    for path in sorted(LABEL_DIR.glob("labels-*.jsonl")):
        with path.open(encoding="utf-8") as file:
            for line in file:
                if line.strip():
                    record = json.loads(line)
                    by_labeler.setdefault(record["labeler"], {})[record["key"]] = record
    merged: dict[str, dict] = {}
    conflicts: set[str] = set()
    for records in by_labeler.values():
        for key, record in records.items():
            if key in merged and merged[key]["label"] != record["label"]:
                conflicts.add(key)
            merged[key] = record
    if conflicts:
        print(f"標註者答案衝突捨棄 {len(conflicts)} 張")
    return {key: record for key, record in merged.items() if key not in conflicts}


def embed_photos(names: list[str], urls: list[str], workers: int) -> dict[str, dict[str, np.ndarray]]:
    """回傳 backbone → url → 向量；照片只下載一次，各模型分別快取。"""
    caches: dict[str, dict[str, np.ndarray]] = {}
    for name in names:
        path = LABEL_DIR / f"emb-{name}.npz"
        caches[name] = {}
        if path.exists():
            data = np.load(path)
            caches[name] = dict(zip(data["urls"].tolist(), data["vectors"]))

    missing = [url for url in urls if any(url not in cache for cache in caches.values())]
    if missing:
        pending = [name for name in names if any(url not in caches[name] for url in missing)]
        print(f"計算 {len(missing)} 張照片的向量：{', '.join(pending)}")
        backbones = [Backbone(name) for name in pending]
        with (
            httpx.Client(timeout=30, follow_redirects=True) as client,
            ThreadPoolExecutor(max_workers=workers) as pool,
        ):
            for start in range(0, len(missing), 32):
                batch = missing[start : start + 32]
                images = list(pool.map(lambda url: fetch_image(client, url, 512), batch))
                valid = [(url, image) for url, image in zip(batch, images) if image is not None]
                for backbone in backbones:
                    todo = [(url, image) for url, image in valid if url not in caches[backbone.name]]
                    if todo:
                        vectors = backbone.embed([image for _, image in todo])
                        caches[backbone.name].update(zip((url for url, _ in todo), vectors))
        for backbone in backbones:
            cache = caches[backbone.name]
            np.savez(
                LABEL_DIR / f"emb-{backbone.name}.npz",
                urls=np.array(list(cache)),
                vectors=np.stack(list(cache.values())),
            )
    return caches


def evaluate(name: str, X: np.ndarray, y: np.ndarray) -> dict:
    from sklearn.metrics import confusion_matrix
    from sklearn.model_selection import StratifiedKFold, cross_val_predict

    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=0)
    proba = cross_val_predict(make_classifier(), X, y, cv=folds, method="predict_proba")
    proba = proba[:, [sorted(set(y)).index(label) for label in CLASSES]]
    predicted = np.array(CLASSES)[proba.argmax(axis=1)]
    accuracy = float((predicted == y).mean())
    print(f"\n[{name}] {len(y)} 張｜準確率 {accuracy:.1%}")

    matrix = confusion_matrix(y, predicted, labels=list(CLASSES))
    print("  實際＼預測" + "".join(f"{NAMES[label]:>10}" for label in CLASSES))
    for label, row in zip(CLASSES, matrix):
        print(f"  {NAMES[label]:<10}" + "".join(f"{count:>12}" for count in row))

    # 篩選「乾濕分離」時，使用者看到的是 P(hard) 夠高的房源。
    p_hard = proba[:, 0]
    is_hard = y == "hard"
    print("  乾濕分離門檻｜判為乾濕分離｜精確率｜召回率")
    rows = []
    for threshold in THRESHOLDS:
        shown = (predicted == "hard") & (p_hard >= threshold)
        precision = float(is_hard[shown].mean()) if shown.any() else float("nan")
        recall = float((shown & is_hard).sum() / is_hard.sum())
        rows.append({"threshold": threshold, "precision": precision, "recall": recall})
        print(f"  {threshold:>11.1f}｜{shown.sum():>10}｜{precision:>6.0%}｜{recall:>6.0%}")
    return {"accuracy": accuracy, "thresholds": rows}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backbone", nargs="*", default=["siglip2-base", "dinov2-large"], choices=BACKBONES)
    parser.add_argument(
        "--combo", nargs="*", default=["siglip2-base+dinov2-large"],
        help="合併多個模型的向量再訓練",
    )
    parser.add_argument("--workers", type=int, default=8, help="圖片下載執行緒數")
    args = parser.parse_args()

    import joblib

    warnings.filterwarnings("ignore", category=FutureWarning, module="sklearn")
    labels = load_labels()
    print(f"標註 {len(labels)} 張｜{dict(Counter(record['label'] for record in labels.values()))}")

    combos = [combo.split("+") for combo in args.combo]
    needed = list(dict.fromkeys(args.backbone + [name for combo in combos for name in combo]))
    urls = [record["url"] for record in labels.values()]
    caches = embed_photos(needed, urls, args.workers)

    feature_sets = {name: [name] for name in args.backbone} | {"+".join(c): c for c in combos}
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    summary = []
    for name, parts in feature_sets.items():
        records = [r for r in labels.values() if all(r["url"] in caches[p] for p in parts)]
        X = np.stack([np.concatenate([caches[p][r["url"]] for p in parts]) for r in records])
        y = np.array([MERGE[r["label"]] for r in records])
        metrics = evaluate(name, X, y)
        final = make_classifier().fit(X, y)
        path = MODEL_DIR / f"{name}.joblib"
        joblib.dump(
            {"backbone": name, "classes": list(final.classes_), "pipeline": final,
             "trained_on": len(y), "cv": metrics},
            path,
        )
        summary.append((name, metrics))
        print(f"  模型存到 {path}")

    print("\n===== 總結（5 折交叉驗證）=====")
    for name, metrics in summary:
        best = metrics["thresholds"][0]
        print(f"{name:<28}準確率 {metrics['accuracy']:.1%}｜乾濕分離 精確 {best['precision']:.0%} 召回 {best['recall']:.0%}")


if __name__ == "__main__":
    main()
