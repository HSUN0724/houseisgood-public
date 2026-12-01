# Demo Site

FastAPI + SQLAlchemy 後端，React + Vite 前端。

## 分層（後端 `backend/`）

```
routers/      HTTP 介面，只負責請求與回應
deps.py       依賴組裝：建立 Session 並注入 repository / service
services/     商業邏輯與交易邊界（@Transactional）
repositories/ 資料存取，接收顯式傳入的 Session
models/       SQLAlchemy ORM 模型（共用 db/base.py 的 Base）
schemas/      Pydantic 回應模型
db/           Engine、SessionLocal、Base、交易裝飾器
```

Session 由 `deps.get_session` 以請求為單位建立，並顯式傳入 repository 與
service，不使用全域狀態。

## 環境需求

- Python 3.11 以上、Node.js 20 以上。
- 資料庫檔需存在於 `data/house.db`；設定預設會以專案根目錄推導絕對路徑，
  因此從任何工作目錄啟動都會連到同一個檔案，檔案不存在時會直接連線失敗，
  而不是建立空的資料庫。

## 安裝與啟動

後端：

```bash
uv sync
uv run uvicorn backend.main:app --reload
```

以上**不含偵測功能**（未安裝 detection extra）：`GET /api/detection/models` 會回
`available: false`，前端自動隱藏分析介面，其餘功能照常。要啟用偵測：

```bash
uv run --extra detection uvicorn backend.main:app --reload
```

前端（另開一個終端）：

```bash
cd frontend
npm install
npm run dev
```

前端開發伺服器（http://localhost:5173）會把 `/api` 代理到後端
（http://127.0.0.1:8000），因此後端不需設定 CORS。

API 文件位於 http://127.0.0.1:8000/docs

## 設定

複製 `.env.example` 為 `.env` 後調整，可用欄位見 `backend/config/settings.py`。

## 端點

| 方法 | 路徑                    | 參數與說明                                             |
| ---- | ----------------------- | ------------------------------------------------------ |
| GET  | `/api/houses`           | `limit` `offset` `district` `rent_min` `rent_max` `mrt` `sort` |
| GET  | `/api/houses/{house_id}` | 房源詳細資料與圖片                                      |
| GET  | `/api/meta/districts`   | 行政區與捷運距離分桶選項（供篩選下拉使用）              |
| GET  | `/api/detection/models` | 可用偵測模型清單                                        |
| POST | `/api/detection/analyze` | `{ house_id, sort_order, model_id?, conf }` → 圖片物件偵測 |

`sort` 可為 `newest`（預設，上架日期降序）、`rent_asc`、`rent_desc`。

## 圖片偵測（YOLO）

詳細頁點擊圖片即可用 YOLO 分析，疊加偵測框並在側邊列出物件。

### 安裝

```bash
uv sync --extra detection
```

### 權重檔

預設目錄為 `data/models/`（在 AWS 上同樣成立）。開發機通常把權重放外接碟，
於 `.env` 設定：

```env
DETECTION_MODEL_DIR="/path/to/models/"
```

YOLO-World 系列需要 CLIP 文字編碼器（`ViT-B/32`）。ultralytics 預設會把它
下載到它自己的 `weights_dir/clip`（在開發機常因相對路徑而落到 `demo_site/weights/clip/`）；
本專案在載入 YOLO-World 前會把該路徑改到 `DETECTION_MODEL_DIR/clip`，
因此預設即為 `data/models/clip/ViT-B-32.pt`，與 YOLO 權重放在一起。

`GET /api/detection/models` 只會列出權重檔實際存在的模型；未安裝偵測相依或
目錄不存在時，服務照常啟動、前端自動隱藏分析介面（優雅降級）。

### 換模型

- **同家族換權重**：改 `backend/detection/catalog.py` 的 `DEFAULT_CATALOG` 一筆。
- **換框架（ONNX / OpenVINO…）**：實作 `backend/detection/base.py` 的 `Detector`
 協定，並在 `backend/detection/backends/__init__.py` 的 `BACKENDS` 註冊一行。

推論以全域鎖序列化（ultralytics 的 predictor 非執行緒安全、MPS 併發會崩潰）；
吞吐擴展靠多 worker 程序，而非多執行緒。

### SigLIP 2 全圖分類（是否含窗）

`siglip2-base` 使用 `google/siglip2-base-patch16-224` 判斷**整張照片是否包含窗戶**。
SigLIP 2 是圖文對齊編碼器，**不做定位**：達門檻時回傳一個涵蓋全圖的框
（`box = (0, 0, W, H)`），未達門檻回空清單，因此可與 YOLO-World 並列比較，
但框代表「全圖判定」而非物件位置。

- 權重為 Hugging Face 模型目錄，放在 `DETECTION_MODEL_DIR` 底下：
  ```bash
  uv run hf download google/siglip2-base-patch16-224 \
    --local-dir data/models/siglip2-base-patch16-224
  ```
- 分類提示（正/負候選、模板）寫在
  `backend/detection/backends/siglip2_backend.py` 的 `PRESENCE_LABELS`，可依實際
  資料調整。此 checkpoint 的 logit 含很負的 `logit_bias`，單一 prompt 的
  sigmoid 恆接近 0，故採「正 vs 負」的相對 softmax 當分數。
- 分數校準對 prompt 敏感，建議以實際標註資料調整 `PRESENCE_LABELS` 與前端信心門檻
  （0.5 是合理起點）。

### Laya Vision 全圖分類（是否含窗）

`laya-vision` 使用 `thaitea/laya-vision`（201M 非生成式決策 VLM）以是非題
（`noul`）判斷**整張照片是否包含窗戶**，回傳校準過的機率。與 SigLIP 2 一樣
**不做定位**：達門檻時回傳涵蓋全圖的框（`box = (0, 0, W, H)`），未達門檻回空清單。

- 權重為 Hugging Face checkpoint 目錄，放在 `DETECTION_MODEL_DIR` 底下：
  ```bash
  uv run hf download thaitea/laya-vision \
    --local-dir data/models/laya-vision
  ```
- 問句寫在 `backend/detection/backends/laya_backend.py` 的 `QUESTIONS`，可調整。
- 機率校準對領域敏感；建議以自家標註資料用官方 `agent.calibrate` 重新擬合溫度再定門檻。
- **限制**：僅英文、一次一張圖且縮成單一 512px tile；**只給「有無」，不支援計數或定位**。
  若要數窗戶數量或要框，請用 YOLO-World（框數即數量）。
- ⚠️ **授權**：程式 Apache-2.0，但**權重為 CC BY-NC-SA 4.0（非商用）**；商用環境請改用 SigLIP 2。

### 部署到 AWS

純路徑驅動設計，三種形態皆可：容器（權重烤進 image）、EC2（權重放 EBS 以
env 指路徑）、Lambda 容器映像（建議預設模型用 nano）。

- Linux 上 torch 已釘 CPU-only wheel（見 `pyproject.toml` 的 `pytorch-cpu`
  index），避免預設 CUDA 版把 image 撐到 2.5–3GB。
- 記憶體估算：每 worker ≈ torch 執行期 300–500MB + 常駐模型 100–400MB。
  `DETECTION_MAX_LOADED_MODELS` 預設 5（支援前端多模型比較），五個模型全駐留
  約 1.3GB；**≤2GB 記憶體機型請設回 2**。
- 後端會主動外連抓 591 圖片，私有子網需 NAT Gateway。

### 系統相依（headless Linux）

`ultralytics` 依賴 `opencv-python`，其 `import cv2` 需要 OpenGL 函式庫，
Ubuntu 乾淨環境預設沒有，會拋 `ImportError: libGL.so.1: cannot open
shared object file`。在 EC2 上先安裝：

```bash
sudo apt-get update
sudo apt-get install -y libgl1 libglib2.0-0 libsm6 libxext6
```

（`libgl1` 提供 `libGL.so.1`；`libglib2.0-0`、`libsm6`、`libxext6` 是裝完
後常接著缺的第二批。未來容器化時 Dockerfile 需包含同一組 apt 套件。）

### systemd 範例

後端入口已更名為 `backend.main:app`：

```ini
[Unit]
Description=House Web backend
After=network.target

[Service]
WorkingDirectory=/home/ubuntu/demo_site_aws
Environment=DETECTION_MODEL_DIR=/home/ubuntu/demo_site_aws/data/models
ExecStart=/home/ubuntu/demo_site_aws/.venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

記得把權重檔放到 `DETECTION_MODEL_DIR` 指向的位置；未放置時偵測功能會優雅
降級（`GET /api/detection/models` 回 `available: false`），其他功能不受影響。

## 前端結構

```
frontend/src/
  api/         後端契約型別與 fetch 包裝
  hooks/       useFetch（loading/error/data + 取消競態）
  pages/       列表頁（篩選/分頁）與詳細頁（圖廊）
  components/  卡片、篩選列、分頁、圖廊、三態容器
  styles/      設計 tokens 與全域樣式
```

列表頁的篩選與頁碼同步到 URL query string，重整與分享連結不會遺失狀態。
