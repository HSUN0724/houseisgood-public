"""訓練裝潢等級／屋況分類器：照片向量（SigLIP 2／DINOv2）+ 邏輯迴歸。

OpenCLIP 已移除（兩項測試都沒有勝出），比較數據見 docs/ml/openclip-evaluation.md。

用法（在 wow_site/ 下，先 `uv sync --extra vlm`，並用 label_renovation.py 標註）：
    uv run python scripts/train_renovation.py                         # 所有模型都比
    uv run python scripts/train_renovation.py --backbone siglip2-base
    uv run python scripts/train_renovation.py --target tier           # 只訓練裝潢等級
    uv run python scripts/train_renovation.py --all-photos            # 用全部照片，不只標註時的 6 張
    uv run python scripts/train_renovation.py --backbone --combo siglip2-so400m+dinov2-large

流程：

1. 每間房源的照片（預設與標註時看到的同一批）逐張轉成向量並正規化，同一間取平均。
   向量快取在 output/renovation_labels/emb-<backbone>.npz，換分類器或補標註
   不必重算已有的照片。
2. 5 折交叉驗證：每一間都恰好當一次考題，報告準確率、混淆矩陣，以及不同
   信心門檻下「有分類的比例 / 準確率」的取捨。正則化強度在每一折內部再用
   交叉驗證挑，避免偷看考題。
3. 用全部標註重新訓練一次，存到 output/renovation_models/<backbone>-<target>.joblib。

標成 unknown 的房源不參與訓練。多位標註者標同一間但答案不同時，該間捨棄並列出。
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

from renovation_photos import fetch_image, photo_urls

LABEL_DIR = Path("output/renovation_labels")
MODEL_DIR = Path("output/renovation_models")
TARGETS = {
    "tier": ("basic", "standard", "premium"),
    "condition": ("good", "fair", "poor"),
}
NAMES = {
    "basic": "簡易", "standard": "中等", "premium": "高階",
    "good": "良好", "fair": "普通", "poor": "待改善",
}
THRESHOLDS = (0.0, 0.5, 0.6, 0.7, 0.8)


class Backbone:
    """把 PIL 圖片轉成正規化向量；各家模型的載入方式不同，介面統一成 embed()。"""

    def __init__(self, name: str, *, local_files_only: bool = False) -> None:
        import torch

        self.name = name
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        # fp16 只在 GPU 上划算；伺服器（CPU）上 fp16 反而慢，部分運算也不支援。
        dtype = torch.float16 if self.device == "cuda" else torch.float32
        if name in SIGLIP_MODELS:
            from transformers import AutoModel, AutoProcessor

            model_id = SIGLIP_MODELS[name]
            self.model = AutoModel.from_pretrained(model_id, dtype=dtype, local_files_only=local_files_only).to(self.device).eval()
            processor = AutoProcessor.from_pretrained(model_id, local_files_only=local_files_only)
            self.preprocess = lambda images: processor(images=images, return_tensors="pt")["pixel_values"].to(dtype)
            self.encode = self.model.get_image_features
        elif name == "dinov2-large":
            from transformers import AutoImageProcessor, AutoModel

            model_id = "facebook/dinov2-large"
            self.model = AutoModel.from_pretrained(model_id, dtype=dtype, local_files_only=local_files_only).to(self.device).eval()
            processor = AutoImageProcessor.from_pretrained(model_id, local_files_only=local_files_only)
            self.preprocess = lambda images: processor(images=images, return_tensors="pt")["pixel_values"].to(dtype)

            # DINOv2 沒有圖文對齊的投影層；線性分類慣例是 CLS token 接上 patch token 平均。
            def encode(pixels):
                hidden = self.model(pixel_values=pixels).last_hidden_state
                return torch.cat([hidden[:, 0], hidden[:, 1:].mean(dim=1)], dim=-1)

            self.encode = encode
        else:
            raise SystemExit(f"未知的 backbone：{name}")

    def embed(self, images: list) -> np.ndarray:
        import torch

        with torch.inference_mode():
            features = self.encode(self.preprocess(images).to(self.device))
            if not isinstance(features, torch.Tensor):  # 新版 transformers 回傳 ModelOutput
                features = features.pooler_output
            features = torch.nn.functional.normalize(features.float(), dim=-1)
        return features.cpu().numpy()


SIGLIP_MODELS = {
    "siglip2-base": "google/siglip2-base-patch16-224",
    "siglip2-so400m": "google/siglip2-so400m-patch14-384",
}
BACKBONES = (*SIGLIP_MODELS, "dinov2-large")


def load_labels() -> tuple[dict[int, dict], list[int]]:
    """合併所有 labels-*.jsonl；同一位標註者以最後一筆為準，不同人答案衝突就捨棄。"""
    by_labeler: dict[str, dict[int, dict]] = {}
    for path in sorted(LABEL_DIR.glob("labels-*.jsonl")):
        with path.open(encoding="utf-8") as file:
            for line in file:
                if line.strip():
                    record = json.loads(line)
                    by_labeler.setdefault(record["labeler"], {})[record["listing_id"]] = record
    merged: dict[int, dict] = {}
    conflicts: set[int] = set()
    for records in by_labeler.values():
        for listing_id, record in records.items():
            previous = merged.get(listing_id)
            if previous and (previous["tier"], previous["condition"]) != (record["tier"], record["condition"]):
                conflicts.add(listing_id)
            merged[listing_id] = record
    for listing_id in conflicts:
        merged.pop(listing_id)
    return merged, sorted(conflicts)


def embed_listings(
    backbone_names: list[str], sample: list[dict], workers: int
) -> dict[str, dict[int, np.ndarray]]:
    """回傳 backbone → listing_id → 平均向量。

    照片只下載一次、同時交給所有模型；每個模型各自快取，已算過的照片不重算。
    """
    caches: dict[str, dict[str, np.ndarray]] = {}
    for name in backbone_names:
        cache_path = LABEL_DIR / f"emb-{name}.npz"
        caches[name] = {}
        if cache_path.exists():
            data = np.load(cache_path)
            caches[name] = dict(zip(data["urls"].tolist(), data["vectors"]))

    urls = list(dict.fromkeys(photo["url"] for item in sample for photo in item["photos"]))
    missing = [url for url in urls if any(url not in cache for cache in caches.values())]
    if missing:
        pending = [name for name in backbone_names if any(url not in caches[name] for url in missing)]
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
                print(f"  {min(start + 32, len(missing))}/{len(missing)}", end="\r")
        print()
        for backbone in backbones:
            cache = caches[backbone.name]
            np.savez(
                LABEL_DIR / f"emb-{backbone.name}.npz",
                urls=np.array(list(cache)),
                vectors=np.stack(list(cache.values())),
            )
            del backbone.model  # 依序釋放顯示記憶體

    result: dict[str, dict[int, np.ndarray]] = {}
    for name, cache in caches.items():
        result[name] = {}
        for item in sample:
            vectors = [cache[photo["url"]] for photo in item["photos"] if photo["url"] in cache]
            if vectors:
                mean = np.mean(vectors, axis=0)
                result[name][item["listing_id"]] = mean / np.linalg.norm(mean)
    return result


def make_classifier():
    from sklearn.linear_model import LogisticRegressionCV
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    # class_weight="balanced"：高階、待改善樣本少，不加權會被多數類別淹沒。
    return make_pipeline(
        StandardScaler(),
        LogisticRegressionCV(
            Cs=np.logspace(-4, 1, 12),
            cv=4,
            class_weight="balanced",
            scoring="balanced_accuracy",
            max_iter=5000,
        ),
    )


def evaluate(name: str, target: str, X: np.ndarray, y: np.ndarray) -> dict:
    from sklearn.metrics import balanced_accuracy_score, confusion_matrix
    from sklearn.model_selection import StratifiedKFold, cross_val_predict

    classes = TARGETS[target]
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=0)
    proba = cross_val_predict(make_classifier(), X, y, cv=folds, method="predict_proba")
    # cross_val_predict 的欄位順序是排序後的類別名，轉回 classes 的順序。
    order = [sorted(set(y)).index(label) for label in classes]
    proba = proba[:, order]
    predicted = np.array(classes)[proba.argmax(axis=1)]
    confidence = proba.max(axis=1)

    accuracy = float((predicted == y).mean())
    balanced = float(balanced_accuracy_score(y, predicted))
    print(f"\n[{name}｜{target}] {len(y)} 間｜準確率 {accuracy:.1%}｜各類平均召回率 {balanced:.1%}")

    matrix = confusion_matrix(y, predicted, labels=list(classes))
    header = "".join(f"{NAMES[label]:>8}" for label in classes)
    print(f"  實際＼預測{header}")
    for label, row in zip(classes, matrix):
        print(f"  {NAMES[label]:<8}" + "".join(f"{count:>10}" for count in row))
    if target == "tier":
        # 簡易被判成高階（或反過來）比相鄰等級搞混嚴重得多，單獨列出。
        severe = int(((y == "basic") & (predicted == "premium")).sum() + ((y == "premium") & (predicted == "basic")).sum())
        print(f"  簡易↔高階 嚴重錯誤：{severe} 間")

    print("  信心門檻｜有分類的比例｜這些房源的準確率")
    rows = []
    for threshold in THRESHOLDS:
        kept = confidence >= threshold
        if kept.any():
            kept_accuracy = float((predicted[kept] == y[kept]).mean())
            rows.append({"threshold": threshold, "coverage": float(kept.mean()), "accuracy": kept_accuracy})
            print(f"  {threshold:>7.1f}｜{kept.mean():>11.0%}｜{kept_accuracy:>15.1%}")
    return {"accuracy": accuracy, "balanced_accuracy": balanced, "thresholds": rows}


def with_all_photos(sample: list[dict]) -> list[dict]:
    """把 sample.json 裡挑過的 6 張換成該房源的全部照片。"""
    from sqlalchemy import select

    from backend.models.source import Listing
    from backend.persistence.db.session import SessionLocal

    ids = [item["listing_id"] for item in sample]
    with SessionLocal() as db:
        listings = {listing.id: listing for listing in db.scalars(select(Listing).where(Listing.id.in_(ids)))}
    return [
        {
            **item,
            "photos": [
                {"position": position, "url": url}
                for position, url in photo_urls(listings[item["listing_id"]])
            ],
        }
        for item in sample
        if item["listing_id"] in listings
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backbone", nargs="*", default=list(BACKBONES), choices=BACKBONES)
    parser.add_argument(
        "--combo", nargs="*", default=[],
        help="合併多個模型的向量再訓練，例如 siglip2-so400m+dinov2-large",
    )
    parser.add_argument("--target", nargs="*", default=list(TARGETS), choices=list(TARGETS))
    parser.add_argument("--all-photos", action="store_true", help="用房源的全部照片，而非標註時的 6 張")
    parser.add_argument("--workers", type=int, default=8, help="圖片下載執行緒數")
    args = parser.parse_args()

    import joblib

    # LogisticRegressionCV 每一折都會印 1.10 版參數異動的 FutureWarning，淹沒結果。
    warnings.filterwarnings("ignore", category=FutureWarning, module="sklearn")

    sample = json.loads((LABEL_DIR / "sample.json").read_text(encoding="utf-8"))
    labels, conflicts = load_labels()
    print(f"標註 {len(labels)} 間" + (f"，標註者答案衝突捨棄 {len(conflicts)} 間：{conflicts}" if conflicts else ""))
    sample = [item for item in sample if item["listing_id"] in labels]
    if args.all_photos:
        sample = with_all_photos(sample)
        print(f"改用全部照片：共 {sum(len(item['photos']) for item in sample)} 張")

    combos = [combo.split("+") for combo in args.combo]
    for name in {name for combo in combos for name in combo} - set(BACKBONES):
        raise SystemExit(f"未知的 backbone：{name}")
    needed = list(dict.fromkeys(args.backbone + [name for combo in combos for name in combo]))
    vectors_by_backbone = embed_listings(needed, sample, args.workers)

    feature_sets = {name: vectors_by_backbone[name] for name in args.backbone}
    for combo in combos:
        shared = set.intersection(*(set(vectors_by_backbone[name]) for name in combo))
        feature_sets["+".join(combo)] = {
            listing_id: np.concatenate([vectors_by_backbone[name][listing_id] for name in combo])
            for listing_id in shared
        }

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    suffix = "-all" if args.all_photos else ""
    summary = []
    for backbone_name, vectors in feature_sets.items():
        for target in args.target:
            rows = [
                (vectors[listing_id], record[target])
                for listing_id, record in labels.items()
                if listing_id in vectors and record[target] in TARGETS[target]
            ]
            X = np.stack([vector for vector, _ in rows])
            y = np.array([label for _, label in rows])
            print(f"\n[{backbone_name}｜{target}] 類別分布：{dict(Counter(y))}")
            metrics = evaluate(backbone_name, target, X, y)

            final = make_classifier().fit(X, y)
            path = MODEL_DIR / f"{backbone_name}{suffix}-{target}.joblib"
            joblib.dump(
                {
                    "backbone": backbone_name,
                    "all_photos": args.all_photos,
                    "target": target,
                    "classes": list(final.classes_),
                    "pipeline": final,
                    "trained_on": len(y),
                    "cv": metrics,
                },
                path,
            )
            summary.append((backbone_name, target, metrics))
            print(f"  模型存到 {path}")

    print("\n===== 總結（5 折交叉驗證）=====")
    for backbone_name, target, metrics in summary:
        print(
            f"{backbone_name + suffix:<34}{target:<10}"
            f"準確率 {metrics['accuracy']:.1%}｜各類平均召回率 {metrics['balanced_accuracy']:.1%}"
        )


if __name__ == "__main__":
    main()
