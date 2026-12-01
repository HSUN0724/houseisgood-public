"""獨立 VLM 程序：只讀圖片並輸出 JSON，不存取資料庫、不自動下載模型。"""
import contextlib
import io
import json
import sys


def predict(mode, photos):
    import joblib
    from PIL import Image
    from backend.config.settings import settings
    from backend.persistence.storage.seaweedfs import create_seaweedfs_storage
    from scripts.train_renovation import Backbone
    from scripts import classify_renovation as renovation, classify_bathroom as bathroom

    path = settings.renovation_model_path if mode == "renovation" else settings.bathroom_model_path
    bundle = joblib.load(path)
    if mode == "renovation" and (bundle["target"] != "tier" or bundle.get("all_photos")):
        raise ValueError("只支援以最多 6 張照片訓練的 tier 分類器")
    backbones = [Backbone(name, local_files_only=True) for name in bundle["backbone"].split("+")]
    storage = create_seaweedfs_storage(settings)
    images = []
    # 不把漏讀照片當成正常完成；失敗保留既有房源，供日後補跑。
    for photo in photos:
        with Image.open(io.BytesIO(storage.get(photo["storage_key"]))) as image:
            image = image.convert("RGB")
            image.thumbnail((512, 512))
            images.append(image)
    if mode == "renovation":
        probabilities = renovation.predict_probabilities(bundle, backbones, [images])[0]
        tier = renovation.RENOVATION_TIER_VALUES[int(probabilities.argmax())]
        return {"tier": tier, **{f"p_{key}": float(value) for key, value in zip(renovation.RENOVATION_TIER_VALUES, probabilities)},
                "model": renovation.model_tag(path, bundle)}
    return {"model": bathroom.model_tag(path, bundle), "evidence": [
        {"storage_key": photo["storage_key"], **result}
        for photo, result in zip(photos, bathroom.predict_photos(bundle, backbones, images))
    ]}


def main():
    job = json.load(sys.stdin)
    if job["mode"] not in ("renovation", "bathroom") or not job["photos"]:
        raise ValueError("無效的居住環境分析工作")
    # 模型診斷訊息不能混入回傳 JSON。
    with contextlib.redirect_stdout(sys.stderr):
        result = predict(job["mode"], job["photos"])
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
