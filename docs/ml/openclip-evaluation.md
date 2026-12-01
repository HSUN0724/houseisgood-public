# OpenCLIP 測試比較紀錄

整理日期：2026-11-07

OpenCLIP ViT-B/32 在兩項測試都輸給 SigLIP2，最後沒有任何上線功能使用。這份文件保留它的完整測試數據，之後專案就不再支援 OpenCLIP。

| 測試 | OpenCLIP | 勝出的模型 | 差距 |
| --- | --- | --- | --- |
| 裝潢等級（299 間，5 折 CV） | 63.5% | SigLIP2 Base + DINOv2 Large 70.9% | −7.4 個百分點 |
| 屋況（298 間，5 折 CV） | 72.5% | DINOv2 Large（全部照片）75.2% | −2.7 個百分點 |
| 591 照片空間辨識（93 張，Top-1） | 69.9% | SigLIP2 74.2% | −4.3 個百分點 |

- 模型：`laion/CLIP-ViT-B-32-laion2B-s34B-b79K`（open_clip 名稱 `ViT-B-32`，`pretrained="laion2b_s34b_b79k"`），快取約 578 MB。
- 移除前最後一個支援 OpenCLIP 的版本是 commit `e810811`。要重跑時可從該版本取出 `wow_site/scripts/train_renovation.py`，並安裝 `open_clip_torch>=2.24`。
- 其他 backbone 的完整比較見 [照片分類器測試比較](./classifier-evaluation.md) 與 [YOLO 物件偵測測試比較](./yolo-evaluation.md)。

## 測試一：裝潢等級與屋況分類器的 backbone

OpenCLIP 是 `scripts/train_renovation.py` 比較的 4 種 backbone 之一。作法和其他 backbone 相同：照片轉成向量、同一間物件取平均，接 LogisticRegressionCV，以 5 折交叉驗證評分。

### 資料

- 302 間人工標註物件（`output/renovation_labels/labels-hsun.jsonl`）。
- 裝潢等級：簡易 131、中等 112、高階 58（不含無法判斷 1 間）。
- 屋況：良好 185、普通 97、待改善 18（不含無法判斷 2 間）。

### 結果：各 backbone 比較

| Backbone | 裝潢（前 6 張） | 裝潢（全部照片） | 屋況（前 6 張） | 屋況（全部照片） |
| --- | --- | --- | --- | --- |
| **OpenCLIP ViT-B/32** | **63.5%** | **63.5%** | **72.5%** | **70.1%** |
| SigLIP2 Base | 63.5% | 64.9% | 72.8% | 72.8% |
| SigLIP2 So400m | 63.2% | 64.2% | 72.5% | 71.8% |
| DINOv2 Large | 67.6% | 66.9% | 73.2% | 75.2% |
| SigLIP2 So400m + DINOv2 Large | 69.6% | 67.6% | 73.2% | 72.8% |
| SigLIP2 Base + DINOv2 Large（上線） | 70.9% | 68.9% | 73.2% | 74.2% |

來源：`output/train_6photos.log`、`output/train_allphotos.log`。

- 裝潢等級：OpenCLIP 和 SigLIP2 Base 同為 63.5%，比 DINOv2 低約 4 個百分點，比上線組合低 7.4 個百分點。
- 屋況：各 backbone 差距都在 5 個百分點內；OpenCLIP 用前 6 張時的各類平均召回率 68.2% 是單一模型中最高，但整體準確率沒有勝出，而且屋況模型沒有上線。
- 用全部照片對 OpenCLIP 沒有幫助（裝潢持平、屋況下降 2.4 個百分點）。

### OpenCLIP 裝潢等級混淆矩陣（前 6 張，299 間）

| 實際＼預測 | 簡易 | 中等 | 高階 |
| --- | --- | --- | --- |
| 簡易 | 106 | 19 | 4 |
| 中等 | 29 | 46 | 37 |
| 高階 | 1 | 19 | 38 |

- 「中等」只有 46/112（41%）判對，比上線組合的 57% 低很多；有 37 間被判成高階。
- 簡易↔高階的嚴重錯誤 5 間（上線組合 3 間）。

信心門檻的取捨（前 6 張）：

| 信心門檻 | 有給分類的比例 | 這些物件的準確率 |
| --- | --- | --- |
| 0.0 | 100% | 63.5% |
| 0.5 | 50% | 64.7% |
| 0.6 | 36% | 70.1% |
| 0.7 | 25% | 77.0% |
| 0.8 | 15% | 88.9% |

同樣保留約一半物件時（門檻 0.5），OpenCLIP 準確率 64.7%，上線組合在門檻 0.6（保留 48%）時是 80.6%。

### OpenCLIP 屋況混淆矩陣（前 6 張，298 間）

| 實際＼預測 | 良好 | 普通 | 待改善 |
| --- | --- | --- | --- |
| 良好 | 150 | 31 | 4 |
| 普通 | 24 | 54 | 17 |
| 待改善 | 1 | 5 | 12 |

「待改善」12/18 判對（67%），是各 backbone 中最好的，但樣本只有 18 筆，差 1–2 筆就會改變排名。

## 測試二：591 照片空間辨識（零樣本）

這是早期概念驗證，在 `C:\Users\Hsun\591_room_classifier\`（本機，不進版控）。不訓練分類器，直接比對照片和文字描述（prompt）的相似度，判斷照片是哪一種空間。

### 資料與設定

- 591 租屋照片：30 間物件、305 張；其中 93 張人工標註為 11 類室內空間，當作準確率分母。
- 共同的 11 類：bedroom、bathroom、kitchen、kitchenette、living_room、balcony、entrance、entryway、dining_area、laundry_area、storage_area。
- OpenCLIP prompt 格式：`a photo of a <空間> in a rental apartment`（例如 `a photo of a small kitchenette in a rental apartment`）。
- 程式：`openclip_batch.py`（推論）、`evaluate_openclip.py`（評估）、`compare_openclip_siglip2.py`（與 SigLIP2 比較）。

### 結果

| 模型 | Top-1 | Top-3 | 備註 |
| --- | --- | --- | --- |
| SigLIP2 | **74.2%（69/93）** | **96.8%（90/93）** | 相同 11 類 prompt |
| **OpenCLIP** | **69.9%（65/93）** | **92.5%（86/93）** | |
| Places365（寬鬆對應） | 51.6%（48/93） | Top-5 72.0% | 固定 365 類，需映射到租屋類別 |
| Places365（嚴格對應） | 33.3%（31/93） | Top-5 58.1% | 同上 |

- 兩者都對 58 張、都錯 17 張；只有 SigLIP2 對 11 張，只有 OpenCLIP 對 7 張。
- 第一輪比較（OpenCLIP vs Places365）時，OpenCLIP 曾被選為空間語意的主模型（`openclip_places365_model_recommendation.md`）；加入 SigLIP2 後被取代。

逐類別 Top-1：

| 類別 | 樣本數 | OpenCLIP | SigLIP2 | 差距（SigLIP2 − OpenCLIP） |
| --- | --- | --- | --- | --- |
| bedroom | 37 | 86.5% | 91.9% | +5.4 |
| living_room | 16 | 37.5% | 56.3% | +18.8 |
| bathroom | 14 | 100% | 100% | 0 |
| balcony | 5 | 20.0% | 20.0% | 0 |
| storage_area | 4 | **100%** | 25.0% | −75.0 |
| dining_area | 3 | **33.3%** | 0% | −33.3 |
| entrance | 3 | 66.7% | 66.7% | 0 |
| kitchen | 3 | **33.3%** | 0% | −33.3 |
| kitchenette | 3 | 100% | 100% | 0 |
| laundry_area | 3 | 0% | 100% | +100 |
| entryway | 2 | 50.0% | 100% | +50.0 |

- 樣本最多的臥室與客廳，SigLIP2 都比較好；客廳差距最大（+18.8 個百分點）。
- OpenCLIP 在儲藏區、廚房、餐廳較好，但這幾類只有 3–4 張，差 1 張就是 25–33 個百分點，不足以下結論。

## 為什麼移除

1. 兩項測試都沒有勝出，上線的裝潢與浴室分類器都用 SigLIP2 Base + DINOv2 Large。
2. 推論程式（`classify_renovation.py`、`classify_bathroom.py`、`landlord_environment_worker.py`）依 joblib 的 `backbone` 欄位載入模型，上線模型都是 `siglip2-base+dinov2-large`，不會載入 OpenCLIP。
3. 移除後，批次環境（`uv sync --extra vlm`）少裝 `open_clip_torch` 及其相依套件。
