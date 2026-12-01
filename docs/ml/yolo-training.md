# YOLO 房屋設備物件偵測

本文件記錄 `houseisgood` 專案第一版 YOLO 物件偵測模型的資料匯出、資料整理、環境建立、訓練、評估結果與後續工作。

## 目前狀態

第一版基準模型已完成訓練及獨立 test 集評估：

| 項目 | 結果 |
| --- | ---: |
| 模型 | YOLO26n |
| 類別數 | 31 |
| 圖片數 | 3,031 |
| 房源數 | 302 |
| 標註框數 | 17,259 |
| 訓練停止輪次 | 53（early stopping） |
| 最佳輪次 | 第 34 輪（`results.csv` 的 epoch 33） |
| Test Precision | 0.600 |
| Test Recall | 0.498 |
| Test mAP50 | 0.506 |
| Test mAP50-95 | 0.331 |

最佳權重位於：

```text
runs/detect/house_v1/weights/best.pt
```

這是可重現的基準模型，但還不能把全部 31 類都視為可正式上線。少數類別樣本不足，部分常見類別也需要重新檢查標註定義。

## 快速使用

### 重新訓練

在專案根目錄開啟 PowerShell：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\train_yolo.ps1
```

可覆寫常用參數：

```powershell
.\scripts\train_yolo.ps1 -Epochs 100 -Batch 32 -Device 0 -Name house_v2
```

### 使用最佳模型推論

使用測試工具對單張圖片執行推論：

```powershell
.\.venv-yolo\Scripts\python.exe .\scripts\test_yolo.py `
  .\ml\yolo\dataset_v1\images\test\16440451_001.jpg
```

也可以傳入圖片資料夾或影片。預設載入 `runs/detect/house_v1/weights/best.pt`，並將標註結果儲存在 `runs/detect/predict_test/`。

常用選項：

```powershell
.\.venv-yolo\Scripts\python.exe .\scripts\test_yolo.py 路徑\到\圖片或影片 `
  --conf 0.4 `
  --device 0 `
  --output runs\detect\my_prediction
```

- `--conf`：信心門檻，預設 `0.25`。
- `--device`：指定 `cpu` 或 CUDA 裝置編號，例如 `0`；省略時自動選擇。
- `--model`：改用其他 `.pt` 權重。
- `--output`：指定標註結果的輸出目錄。

## 完整流程

### 1. 從 Label Studio 匯出

1. 進入已標註完成的 Label Studio 專案。
2. 點選右上角 `Export`。
3. 選擇 `YOLO` 格式。
4. 下載 ZIP，不要改動 `classes.txt` 的類別順序，也不要重新命名 `labels/*.txt`。
5. 將 ZIP 放入 `ml/yolo/raw_export/`。

本次原始匯出檔為：

```text
ml/yolo/raw_export/project-2-at-2026-10-06-14-12-bbc87717.zip
```

本次 Label Studio ZIP 包含：

```text
classes.txt
notes.json
labels/*.txt
```

ZIP 內的 `images/` 是空的，因此不能直接交給 Ultralytics 訓練。資料準備腳本會按照標註檔名解析房源 ID，從專案使用的 SeaweedFS 圖片來源下載對應圖片。

### 2. 建立與驗證資料集

執行：

```powershell
python .\scripts\prepare_yolo_dataset.py `
  --export-zip .\ml\yolo\raw_export\project-2-at-2026-10-06-14-12-bbc87717.zip `
  --output .\ml\yolo\dataset_v1
```

腳本會執行以下工作：

- 驗證每行標註是否為 YOLO detection 的 5 欄格式。
- 驗證 class ID 是否落在 `classes.txt` 的有效範圍。
- 驗證中心座標、寬、高是否位於 `[0, 1]`。
- 修正浮點運算造成的極小越界，例如 `1.0000000000000002`。
- 移除完全重複的標註框。
- 依圖片實際檔頭辨識 JPEG、PNG、WebP，避免副檔名與內容不一致。
- 以房源 ID 分組切分，避免同一房源的照片同時出現在 train、val 或 test。
- 產生 `data.yaml` 與 `dataset_manifest.json`。

資料來源預設為：

```text
http://localhost:8333/rental-images/591/<listing_id>/<image_name>.jpg
```

若圖片來源改變，可使用 `--image-base-url` 指定新網址。

### 3. 資料集切分

切分時以房源為單位，而不是逐張圖片隨機分配。這可以避免同一間房源的相似照片同時進入訓練集與測試集，造成評估分數虛高。

| Split | 圖片 | 房源 | 標註框 |
| --- | ---: | ---: | ---: |
| train | 2,387 | 242 | 13,718 |
| val | 311 | 30 | 1,775 |
| test | 333 | 30 | 1,766 |
| 合計 | 3,031 | 302 | 17,259 |

本次自動選出的 grouped split seed 為 `11184`。檢查結果：

- 缺少圖片：0
- 損壞圖片：0
- 重複圖片 stem：0
- 完全重複標註框：0
- 跨 split 的房源 ID：0
- 下載失敗：0

資料集結構：

```text
ml/yolo/dataset_v1/
├── data.yaml
├── classes.txt
├── notes.json
├── dataset_manifest.json
├── images/
│   ├── train/
│   ├── val/
│   └── test/
└── labels/
    ├── train/
    ├── val/
    └── test/
```

### 4. YOLO 環境

YOLO 使用獨立的 `.venv-yolo`，避免影響 API 原本的 `.venv`。

本次已驗證環境：

| 套件／硬體 | 版本 |
| --- | --- |
| Python | 3.14.8 |
| Ultralytics | 8.4.171 |
| PyTorch | 2.14.1+cu130 |
| Torchvision | 0.29.1+cu130 |
| GPU | NVIDIA GeForce RTX 5050 Laptop GPU，約 8 GB VRAM |

重建環境範例：

```powershell
py -3.14 -m venv .venv-yolo
.\.venv-yolo\Scripts\python.exe -m pip install --upgrade pip
.\.venv-yolo\Scripts\python.exe -m pip install `
  torch==2.14.1 torchvision==0.29.1 `
  --index-url https://download.pytorch.org/whl/cu130
.\.venv-yolo\Scripts\python.exe -m pip install ultralytics==8.4.171
```

先確認 GPU：

```powershell
.\.venv-yolo\Scripts\python.exe -c "import torch; print(torch.cuda.is_available()); print(torch.cuda.get_device_name(0))"
```

預期應顯示 `True` 與 GPU 名稱。若顯示 `False`，先停止訓練並檢查 NVIDIA driver、PyTorch CUDA 版本與虛擬環境。

### 5. 訓練參數

`scripts/train_yolo.ps1` 使用的主要參數：

| 參數 | 值 | 原因 |
| --- | ---: | --- |
| pretrained model | `yolo26n.pt` | 先建立速度快、成本低的基準模型 |
| epochs | 100 | 交由 early stopping 決定實際停止點 |
| patience | 20 | 連續 20 輪沒有改善就停止 |
| imgsz | 640 | Ultralytics 常用基準尺寸 |
| batch | 32 | RTX 5050 8 GB 實測可穩定執行 |
| device | 0 | 使用第一張 CUDA GPU |
| workers | 4 | Windows 環境的保守設定 |
| class positive weight | 0.25 | 降低大量類別造成的分類損失影響 |
| save period | 10 | 每 10 輪保留一次 checkpoint |
| seed | 42 | 提高重現性 |

實際 CLI 等價指令：

```powershell
.\.venv-yolo\Scripts\yolo.exe detect train `
  model=yolo26n.pt `
  data=ml/yolo/dataset_v1/data.yaml `
  epochs=100 `
  patience=20 `
  imgsz=640 `
  batch=32 `
  device=0 `
  workers=4 `
  cls_pw=0.25 `
  save_period=10 `
  seed=42 `
  project=runs/detect `
  name=house_v1 `
  exist_ok=True
```

訓練先以 2% 資料、1 epoch 做 smoke test，確認 GPU、資料讀取與模型輸出正常，再開始完整訓練。完整訓練在第 53 輪由 early stopping 正常結束，最佳權重來自第 34 輪。

## 評估結果

### Validation 最佳結果

| Precision | Recall | mAP50 | mAP50-95 |
| ---: | ---: | ---: | ---: |
| 0.515 | 0.472 | 0.484 | 0.317 |

### 獨立 Test 結果

測試使用完全未參與訓練與調參的 333 張圖片：

| Precision | Recall | mAP50 | mAP50-95 | 推論速度 |
| ---: | ---: | ---: | ---: | ---: |
| 0.600 | 0.498 | 0.506 | 0.331 | 約 3.3 ms／張，不含前後處理 |

評估指令：

```powershell
.\.venv-yolo\Scripts\yolo.exe detect val `
  model=runs/detect/house_v1/weights/best.pt `
  data=ml/yolo/dataset_v1/data.yaml `
  split=test `
  device=0 `
  batch=32 `
  workers=4 `
  project=runs/detect `
  name=house_v1_test `
  exist_ok=True
```

### Test 逐類結果

`Clothes dryer` 與 `electric fan` 在 test 集沒有樣本，因此無法計算指標。其餘類別如下：

| 類別 | Test 框數 | Precision | Recall | mAP50 | mAP50-95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Shower head | 11 | 0.569 | 0.364 | 0.394 | 0.208 |
| air conditioner | 91 | 0.653 | 0.670 | 0.729 | 0.514 |
| bathtub | 14 | 0.597 | 0.429 | 0.466 | 0.371 |
| bed | 104 | 0.771 | 0.798 | 0.829 | 0.683 |
| cabinet | 122 | 0.295 | 0.262 | 0.225 | 0.132 |
| chair | 157 | 0.661 | 0.671 | 0.709 | 0.509 |
| curtain | 107 | 0.699 | 0.563 | 0.647 | 0.333 |
| dish dryer | 6 | 0.296 | 0.500 | 0.272 | 0.101 |
| dishwasher | 4 | 1.000 | 0.000 | 0.119 | 0.090 |
| door | 129 | 0.506 | 0.493 | 0.446 | 0.269 |
| electric stove | 3 | 1.000 | 0.000 | 0.015 | 0.006 |
| exhaust fan | 6 | 0.478 | 0.500 | 0.558 | 0.355 |
| gas stove | 18 | 0.661 | 0.389 | 0.548 | 0.229 |
| light | 238 | 0.199 | 0.286 | 0.180 | 0.065 |
| microwave | 11 | 0.414 | 0.455 | 0.358 | 0.274 |
| mirror | 60 | 0.603 | 0.467 | 0.489 | 0.383 |
| oven | 6 | 0.189 | 0.167 | 0.207 | 0.164 |
| range hood | 20 | 0.662 | 0.450 | 0.557 | 0.241 |
| refrigerator | 54 | 0.558 | 0.611 | 0.660 | 0.540 |
| shelf | 7 | 0.485 | 0.143 | 0.158 | 0.096 |
| shower caddy | 11 | 0.409 | 0.636 | 0.505 | 0.326 |
| sink | 85 | 0.745 | 0.635 | 0.671 | 0.528 |
| sofa | 58 | 0.863 | 0.914 | 0.912 | 0.571 |
| table | 87 | 0.453 | 0.632 | 0.532 | 0.284 |
| television | 39 | 0.803 | 0.718 | 0.772 | 0.357 |
| toilet | 49 | 0.899 | 0.857 | 0.941 | 0.842 |
| wardrobe | 46 | 0.708 | 0.652 | 0.689 | 0.449 |
| washing machine | 27 | 0.681 | 0.556 | 0.516 | 0.389 |
| window | 196 | 0.546 | 0.628 | 0.571 | 0.291 |

## 結果分析

### 第一版表現較好的類別

- `toilet`：mAP50 0.941、mAP50-95 0.842。
- `sofa`：mAP50 0.912、Recall 0.914。
- `bed`：mAP50 0.829、mAP50-95 0.683。
- `air conditioner`、`chair`、`refrigerator`、`sink` 也已有可用的基準表現。

### 優先改善的類別

- `Clothes dryer` 只有 5 個框，`electric fan` 只有 4 個框，而且兩者都只出現在 train。現在無法評估泛化能力，必須從更多不同房源補標。
- `dishwasher`、`electric stove`、`dish dryer`、`oven`、`shelf` 的 test 樣本太少，單次命中或漏檢就會大幅改變指標。
- `light` 有 238 個 test 框但 mAP50 只有 0.180，問題不只是資料量。燈具通常尺寸小、種類差異大，應檢查框選一致性，並考慮提高輸入尺寸。
- `cabinet` 有 122 個 test 框但 mAP50 只有 0.225，可能同時包含櫥櫃、收納櫃、床頭櫃等外觀差異大的物件。應先收斂類別定義與標註規則。
- `window` 有足夠樣本但 mAP50-95 只有 0.291，代表大致能找到窗戶，但框的位置精準度仍需改善。

`dishwasher` 與 `electric stove` 顯示 Precision 1.000、Recall 0.000，不代表模型表現良好；這是極少量樣本與預測閾值造成的指標現象。

## 建議的下一輪工作

按優先順序執行：

1. 先把 `best.pt` 接入 `detection/backends/ultralytics_backend.py`，用實際房源圖片確認輸出格式、類別名稱、框與信心值。
2. 為 `Clothes dryer`、`electric fan`、`dishwasher`、`electric stove`、`dish dryer`、`oven`、`shelf` 補充不同房源的照片。
3. 針對 `light`、`cabinet`、`window` 做錯誤分析，檢查漏標、框選尺度與類別邊界。
4. 重新匯出為新版本資料集，例如 `dataset_v2`，不要直接覆蓋原始 Label Studio 匯出。
5. 在同一 test 集比較 v1、v2，確認改善不是來自資料洩漏。
6. 模型通過人工抽查後，再定義正式部署的 confidence threshold；不要直接把 `0.25` 當成產品門檻。

目前 backend 仍載入預訓練的 `yolo26n.pt`：

```python
yolo_model = YOLO("yolo26n.pt").to(device)
```

接入訓練模型時，應改為可設定的模型路徑，預設指向：

```text
runs/detect/house_v1/weights/best.pt
```

模型未輸出某個框，不等於可以確定房源沒有該設備。產品層仍需保留「未看到」與「確定不存在」的差別。

## 測試與維護

資料準備腳本的回歸測試：

```powershell
python -m unittest tests.test_prepare_yolo_dataset
```

目前涵蓋：

- ZIP 標註排序。
- 完全重複框去重。
- WebP 檔頭辨識。
- 清除錯誤副檔名留下的重複圖片。

重新準備資料後，至少確認：

```text
download_errors = []
train/val/test 圖片數等於標註檔數
相同 listing_id 不跨 split
Ultralytics 掃描結果為 0 corrupt
```

## 產出位置

| 內容 | 路徑 |
| --- | --- |
| 資料準備腳本 | `scripts/prepare_yolo_dataset.py` |
| 訓練入口 | `scripts/train_yolo.ps1` |
| 回歸測試 | `tests/test_prepare_yolo_dataset.py` |
| 資料設定 | `ml/yolo/dataset_v1/data.yaml` |
| 資料摘要 | `ml/yolo/dataset_v1/dataset_manifest.json` |
| 訓練參數 | `runs/detect/house_v1/args.yaml` |
| 訓練歷程 | `runs/detect/house_v1/results.csv` |
| 最佳模型 | `runs/detect/house_v1/weights/best.pt` |
| Test 混淆矩陣 | `runs/detect/house_v1_test/confusion_matrix_normalized.png` |

資料集、Label Studio 原始匯出、虛擬環境、訓練結果與權重已加入 `.gitignore`。這些檔案可能包含大量圖片或模型權重，不應直接提交到一般 Git repository；正式共享時應放在受控的物件儲存或模型版本管理服務，並記錄資料版本與模型版本的對應關係。
