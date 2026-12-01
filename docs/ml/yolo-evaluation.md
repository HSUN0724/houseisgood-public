# YOLO 物件偵測測試比較

整理日期：2026-11-07

自訓練的 YOLO26n 以 v2（18 類）最好，val mAP50 0.726／mAP50-95 0.556，但還沒做獨立 test 評估。正式站目前用的是另一個模型 `yolo26m_best.pt`（見 `wow_site/backend/persistence/storage/models.py`）。

| 測試 | 勝出的模型 | 主要成績 | 狀態 |
| --- | --- | --- | --- |
| 自訓練 YOLO26n | house_yolo26n_v2（18 類） | val mAP50 0.726／mAP50-95 0.556 | 未上線，缺 test 評估 |
| 預訓練空間辨識 | SigLIP2 | Top-1 74.2%（93 張） | 概念驗證 |
| 預訓練物件偵測 | YOLO-World | 窗戶 F1 58.6%、召回率 42.2% | 概念驗證，召回率不足 |

- 資料集製作與訓練指令見 [YOLO 訓練與評估說明](./yolo-training.md)。
- 訓練結果與資料集不進版控，放在本機：`runs/detect/`、`ml/yolo/dataset_v1`、`ml/yolo/dataset_v2`；預訓練模型比較放在 `591_room_classifier/`。
- 圖片放在 `docs/ml/images/yolo/`：訓練曲線、混淆矩陣、PR 曲線、驗證批次圖取自本機 `runs/detect/house_yolo26n_v2/`；比較圖由 `results.csv` 與 [`yolo-training.md`](./yolo-training.md) 的數字繪製。
- 照片分類器（裝潢、乾濕分離）的比較見 [照片分類器測試比較](./classifier-evaluation.md)。

## 自訓練 YOLO26n：v1 與 v2

v2 把類別從 31 類精簡到 18 類，資料量增為 2.2 倍，val mAP50 從 0.484 提升到 0.726。兩次的類別與驗證集都不同，所以這個提升是資料與類別一起改變的結果，不是同一個考卷的比較。

### 資料與設定

| 項目 | house_v1 | house_yolo26n_v2 |
| --- | --- | --- |
| 類別數 | 31 | 18 |
| 資料來源 | Label Studio 自己標註的 591 照片（302 間物件） | 合併資料集：591 標註 + Roboflow 補充資料（依來源分組，80/10/10 切分） |
| train／val／test（張） | 2,387／311／333 | 5,367／669／669 |
| 標註框數 | 17,259 | 11,919 |
| 切分方式 | 以物件分組，同一間的照片不會跨 split | 以來源分組 |
| 起始權重 | yolo26n.pt（COCO 預訓練） | yolo26n.pt（COCO 預訓練） |
| epochs／patience | 100／20 | 200／30 |
| 實際停止 | 第 53 輪（early stopping） | 第 134 輪（early stopping） |
| 最佳輪次 | 33 | 104 |
| batch／imgsz | 32／640 | 32／640 |
| 硬體 | RTX 5050 Laptop 8 GB | RTX 5050 Laptop 8 GB |

v2 各類別的標註框數量與框的位置／大小分布（Ultralytics `labels.jpg`）。wardrobe 與 window 最多，bathtub、exhaust fan、microwave 不到 100 個框：

![v2 標註分布](./images/yolo/v2-labels.jpg)

v2 的 18 類：air conditioner、bathtub、bed、exhaust fan、microwave、mirror、range hood、refrigerator、sink、sofa、stove、table、television、toilet、wardrobe、washing machine、window、chair。

### 過程

1. v1：從 Label Studio 匯出 YOLO 格式，用 `prepare_yolo_dataset.py` 驗證標註、下載圖片、以物件分組切分。
2. 先用 2% 資料跑 1 epoch 做 smoke test，再完整訓練。
3. 用獨立 test 集評估 v1，發現部分類別樣本太少或定義模糊（逐類結果見下圖與 [`yolo-training.md`](./yolo-training.md)）。
4. v2：拿掉弱的類別（light、cabinet、door、curtain、shelf、oven 等），把 gas stove 與 electric stove 合併成 stove，並加入 Roboflow 補充資料。292 個多邊形標註轉成矩形框。

![house_v1 逐類 test mAP50](./images/yolo/v1-test-per-class.png)

### 結果

| 指標 | house_v1 | house_yolo26n_v2 |
| --- | --- | --- |
| val Precision | 0.515 | **0.777** |
| val Recall | 0.472 | **0.690** |
| val mAP50 | 0.484 | **0.726** |
| val mAP50-95 | 0.317 | **0.556** |
| test mAP50／mAP50-95 | 0.506／0.331 | 尚未評估 |
| best.pt | 5.2 MB，sha256 `a885f6f3e5b6…` | 5.2 MB，sha256 `26b94642f68f…` |

![v1 與 v2 的 val mAP50 訓練曲線](./images/yolo/v1-vs-v2-map50.png)

- v1 在第 10 輪就達到 mAP50 0.42，之後停在 0.46–0.48，再訓練幫助不大。
- v2 第 1 輪就有 0.43，第 50 輪 0.70，之後緩慢上升到 0.73。
- v1 與原始 COCO 模型在 304 張 591 照片上比較：有偵測結果的圖片從 82.9% 升到 91.4%，每張平均框數從 2.25 升到 4.67。這批照片沒有標註，只能看行為，不能當準確率（`runs/detect/model_comparison/REPORT.md`）。

![原始 yolo26n.pt 與 house_v1 best.pt 的同圖比較](./images/yolo/v1-before-after.jpg)

左：原始 COCO 模型只找到電視；右：house_v1 另外找到床、桌子、衣櫃、鏡子、洗手台、窗、燈與櫃子（部分低信心框仍需人工檢查）。

### v2 訓練佐證

訓練過程（Ultralytics `results.png`）：loss 持續下降，val mAP50 在約第 100 輪後持平，第 134 輪 early stopping。

![v2 訓練曲線](./images/yolo/v2-results.png)

正規化混淆矩陣（每欄是一個實際類別，對角線越深代表該類別越常被認對）：

![v2 正規化混淆矩陣](./images/yolo/v2-confusion-matrix.png)

各類別的 Precision–Recall 曲線：

![v2 PR 曲線](./images/yolo/v2-pr-curve.png)

同一批驗證圖片的人工標註（上）與 v2 預測（下）：

![v2 驗證集人工標註](./images/yolo/v2-val-labels.jpg)

![v2 驗證集預測結果](./images/yolo/v2-val-pred.jpg)

## 預訓練模型比較（591_room_classifier）

不訓練、直接拿現成模型來用時，空間辨識以 SigLIP2 最好（Top-1 74.2%）；物件偵測的開放詞彙模型以 YOLO-World 較好，但窗戶召回率只有 42%，不夠上線，這也是後來改成自己訓練 YOLO 的原因。

完整報告在 `591_room_classifier/` 的 `YOLO模型比較與後續分析.md` 與 `openclip_places365_model_recommendation.md`。

### 測試資料

- 591 租屋照片：30 間物件、305 張。
- 空間類別人工標註 106 張，其中 93 張屬於 11 類室內空間，當作準確率分母。
- 窗戶人工標註 305 張：121 張有窗、184 張沒有。
- 共同設定：信心門檻 0.25、CPU 推論。

### 空間類別：11 類室內空間，93 張

| 模型 | Top-1 | Top-3 | 備註 |
| --- | --- | --- | --- |
| **SigLIP2** | **74.2%（69/93）** | **96.8%（90/93）** | 用 11 類租屋 prompt |
| OpenCLIP | 69.9%（65/93） | 92.5%（86/93） | 同上 |
| Places365（寬鬆對應） | 51.6%（48/93） | Top-5 72.0% | 固定 365 類，需要映射到租屋類別 |
| Places365（嚴格對應） | 33.3%（31/93） | Top-5 58.1% | 同上 |

- SigLIP2 與 OpenCLIP 都對 58 張、都錯 17 張。只有 SigLIP2 對的有 11 張，只有 OpenCLIP 對的有 7 張。
- 浴室兩者都 100%；臥室 86–92%；客廳只有 38–56%。
- 類別樣本很少（陽台、廚房、餐廳各 3–5 張），單一類別的百分比只能參考。

### 物件偵測：4 個預訓練 YOLO

同一張臥室照片的 4 模型偵測結果（`591_room_classifier/model_comparison/comparison/`）。YOLO11n 只有椅子和床（2 個框），沒有冷氣類別；其他 3 個模型都找到冷氣。牆上的窗景裝飾畫，Objects365 判為 picture/frame、YOLO-World 判為 window，可以看出開放詞彙模型也會把「像窗戶的東西」算成窗戶：

![4 個預訓練 YOLO 的同圖比較](./images/yolo/pretrained-4-models.jpg)

| 模型 | 類型 | 大小 | 結論 |
| --- | --- | --- | --- |
| YOLO11n | 固定 COCO 80 類 | 5.6 MB | 缺窗戶、冷氣、衣櫃、洗衣機，只當基準 |
| YOLO26n Objects365 | 固定 Objects365 類 | 6.0 MB | 有冷氣、洗衣機、櫃子，但仍缺窗戶與門 |
| YOLO-World v2（s） | 開放詞彙，可指定 17 類 | 26 MB | 主要候選；約 0.15 秒／張（CPU） |
| YOLOE-26s | 開放詞彙，可指定 17 類 | 31 MB | 比較候選；桌子幾乎偵測不到（1 個框） |

窗戶照片層級評估（唯一完成人工標註的類別）：

| 指標 | YOLO-World | YOLOE |
| --- | --- | --- |
| TP／FP／FN／TN | 51／2／70／182 | 11／0／110／184 |
| Precision | 96.2% | 100% |
| Recall | **42.2%** | 9.1% |
| F1 | **58.6%** | 16.7% |
| Accuracy | **76.4%** | 63.9% |

兩個模型判「有窗」時幾乎都對，但漏掉大部分窗戶，所以「沒偵測到」不能當成「沒有窗戶」。其他類別只有框數，沒有標註，無法判斷哪個模型比較準。

## 外部驗證

house_v1 在 6 張沒參與訓練的新 591 照片上，有 5 張偵測到物件，共 34 個框，其中 23 個（67.6%）信心 ≥ 0.5。這批照片沒有標註，所以只是行為抽查，不能算準確率。

### 過程

1. 從資料庫取最新的 6 間 591 物件，每間取第一張照片，確認物件 ID 都不在 YOLO 的 train／val／test 裡。
2. 用 `house_v1/weights/best.pt`、信心門檻 0.25 推論。
3. 逐張記錄偵測到的類別與信心值（`runs/detect/external_validation_predictions/validation_report.md`）。

### 結果

| 物件 ID | 偵測數 | 平均信心 | 偵測到的類別 |
| --- | --- | --- | --- |
| 21826202 | 4 | 0.607 | window、door、light、cabinet |
| 21878312 | 8 | 0.601 | chair ×3、table、cabinet、window、bed、wardrobe |
| 21880715 | 8 | 0.616 | bed、wardrobe ×2、air conditioner、door、light ×2、chair |
| 21886559 | 9 | 0.688 | chair、bed、air conditioner、window ×2、curtain ×2、table ×2 |
| 21889724 | 5 | 0.735 | bed、wardrobe、light、air conditioner、door |
| 21891436 | 0 | — | 沒有偵測結果 |

偵測數最多的兩張：

![外部驗證 21886559](./images/yolo/external-21886559.jpg)

![外部驗證 21880715](./images/yolo/external-21880715.jpg)

- 信心最高是 bed 0.96，最低是 door 0.28。
- 21891436 沒有任何偵測，還沒人工確認是照片不在 31 類範圍內，還是漏檢。
- v2 還沒做過外部驗證。

## 後續建議

- [ ] 用 v2 的 669 張 test 集跑 `yolo detect val split=test`，補上 test mAP 與逐類結果。
- [ ] 在同一個 test 集上比較 v2（yolo26n）與正式站 `yolo26m_best.pt`，決定上線哪個。
- [ ] 預訓練模型比較只完成窗戶一類；若之後改用自訓練 YOLO，這條線可以停止。
