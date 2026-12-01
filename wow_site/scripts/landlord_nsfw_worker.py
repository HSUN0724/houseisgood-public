"""獨立 CPU 圖片審核；只讀本機暫存圖，不連資料庫、物件儲存或下載權重。

`load_model`／`classify` 由常駐程序 `scripts/nsfw_daemon.py` 重用，
讓模型只載入一次；`predict` 則是單次執行的包裝，供手動除錯與測試使用。
"""
import contextlib
import json
import os
from pathlib import Path
import sys


def configure_environment():
    """TensorFlow 的執行環境；常駐程序與單次執行共用同一組設定。"""
    os.environ.update(KERAS_BACKEND="tensorflow", CUDA_VISIBLE_DEVICES="-1", TF_CPP_MIN_LOG_LEVEL="2",
                      TF_NUM_INTRAOP_THREADS="2", TF_NUM_INTEROP_THREADS="1")


def load_model(weights):
    """建立模型並載入本機權重；不觸發任何自動下載。"""
    if not Path(weights).is_file():
        raise FileNotFoundError("NSFW 權重尚未備妥")
    import opennsfw2 as n2

    # 明確載入本機權重：不呼叫預設的自動下載流程，載入失敗直接拋錯。
    model = n2.make_open_nsfw_model(weights_path=None)
    model.load_weights(weights)
    return model


def classify(model, images):
    """對一批本機圖檔回傳 [{label, sfw, nsfw}]；模型已由呼叫端載入。"""
    import numpy as np
    from PIL import Image
    import opennsfw2 as n2

    inputs = []
    for path in images:
        with Image.open(path) as image:
            inputs.append(n2.preprocess_image(image, n2.Preprocessing.YAHOO))
    probabilities = np.asarray(model.predict(np.stack(inputs), batch_size=4, verbose=0))
    if (probabilities.shape != (len(images), 2) or not np.isfinite(probabilities).all()
            or (probabilities < 0).any() or (probabilities > 1).any()
            or not np.allclose(probabilities.sum(axis=1), 1, atol=1e-3)):
        raise ValueError("NSFW 模型回傳格式無效")
    # 官方輸出順序為 [sfw, nsfw]；沿用最高機率類別，不另設分類門檻。
    return [{"label": ("sfw", "nsfw")[int(row.argmax())], "sfw": float(row[0]), "nsfw": float(row[1])}
            for row in probabilities]


def predict(images, weights):
    """單次執行：載入權重後分類一批圖檔。"""
    return classify(load_model(weights), images)


def main():
    configure_environment()
    payload = json.load(sys.stdin)
    if not isinstance(payload["images"], list) or not 1 <= len(payload["images"]) <= 20:
        raise ValueError("審核圖片清單無效")
    with contextlib.redirect_stdout(sys.stderr):
        predictions = predict(payload["images"], payload["weights"])
    print(json.dumps({"labels": [item["label"] for item in predictions]}))


if __name__ == "__main__":
    main()
