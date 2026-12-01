# WOW 挖屋 文件索引

本資料夾收納 WOW 挖屋專案的文件，依用途分子目錄。

| 目錄 | 內容 |
|---|---|
| [`api/`](./api/README.md) | 後端 API 文件 |
| [`db/`](./db/README.md) | 資料庫結構文件 |
| [`design/`](./design/) | 介面／功能規劃（含線框圖） |
| [`ops/`](./ops/deployment.md) | 正式站維運手冊（部署、重啟、驗證、故障排除） |
| [`ops/backup-site.md`](./ops/backup-site.md) | AWS 備用站維運手冊（冷備開關機、資料同步、切換） |
| [`ml/`](./ml/) | 模型訓練說明與測試比較（照片分類器、YOLO 物件偵測） |
| [`archive/`](./archive/) | 歷史文件（第一版「租得準」規格基準） |

## 快速連結

- [技術總覽（前端、後端、資料庫、模型、部署與流程圖）](./tech-stack.md)
- [wow_site/backend API](./api/wow-site-api.md)
- [wow_site/backend 資料庫結構](./db/wow-site-db.md)
- [圖片物件儲存（SeaweedFS）](./design/storage.md)
- [影像偵測（批次、續跑、投影）](./design/detection.md)
- [房東自刊（分層、流程、模型）](./design/landlord.md)
- [登入介面（前後端已串接）](./design/login.md)
- [登入／註冊／忘記密碼 線框圖](./design/wireframes/login.md)
- [驗證資料模型與會話管理](./design/auth.md)
- [正式站維運手冊](./ops/deployment.md)
- [AWS 備用站維運手冊](./ops/backup-site.md)
- [照片分類器測試比較（裝潢、乾濕分離）](./ml/classifier-evaluation.md)
- [OpenCLIP 測試比較紀錄（已移除）](./ml/openclip-evaluation.md)
- [YOLO 物件偵測測試比較](./ml/yolo-evaluation.md)
- [YOLO 訓練與評估說明（資料集、環境、訓練指令）](./ml/yolo-training.md)
- [systemd 服務設定](../wow_site/deploy/systemd/README.md)
- [Label Studio 標籤清理工具](../scripts/label_studio/README.md)

## 相關程式碼

| 路徑 | 內容 |
|---|---|
| `wow_site/backend/` | FastAPI 後端（房源 + 偵測） |
| `wow_site/frontend/` | Next.js 前端（WOW 挖屋介面） |
| `scripts/label_studio/` | Label Studio 標籤清理工具（孤兒標籤、指定標籤移除） |
