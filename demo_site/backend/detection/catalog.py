"""模型目錄：宣告式描述可供偵測的模型。

換「同家族」模型（例如從 yolo26n 換成別的前綴權重）時，只需在此處
新增/修改一筆 ``ModelSpec``，無需改動任何程式碼。

換「不同框架」（ONNX / OpenVINO / 雲端 API）時，需實作
``backend.detection.base.Detector`` 並在 ``backend.detection.backends.BACKENDS``
註冊，再將本目錄的 ``backend`` 欄位指過去。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ModelSpec:
    id: str                 # 對外/API 使用的穩定識別碼
    label: str              # 給使用者看的顯示名稱
    weights: str            # 權重檔名（.pt）或 HF 模型目錄名（相對 detection_model_dir）
    backend: str = "ultralytics"
    label_map: str = "objects365_zh"
    default_conf: float = 0.25


# 開發機權重檔實際位於外接碟，由 settings.detection_model_dir 指向。
# 生產環境（容器/EC2）則把權重放進該目錄；registry 只會曝光實際存在的模型。
DEFAULT_CATALOG: tuple[ModelSpec, ...] = (
    ModelSpec(id="yolo26n", label="YOLO26 Nano", weights="yolo26n-objv1-150.pt"),
    ModelSpec(id="yolo26s", label="YOLO26 Small", weights="yolo26s-objv1-150.pt"),
    ModelSpec(id="yolo26m", label="YOLO26 Medium", weights="yolo26m-objv1-150.pt"),
    ModelSpec(id="yolo26l", label="YOLO26 Large", weights="yolo26l-objv1-150.pt"),
    ModelSpec(id="yolo26x", label="YOLO26 XLarge", weights="yolo26x-objv1-150.pt"),
    # YOLO-World 為開放詞彙模型，偵測類別寫死於
    # backend.detection.backends.yoloworld_backend（目前僅「窗戶」）。
    ModelSpec(
        id="yoloworld-s",
        label="YOLO-World small（開放詞彙：窗戶, 桌子）",
        weights="yolov8s-worldv2.pt",
        backend="yoloworld",
    ),
    ModelSpec(
        id="yoloworld-x",
        label="YOLO-World XLarge（開放詞彙：窗戶, 桌子）",
        weights="yolov8x-worldv2.pt",
        backend="yoloworld",
    ),
    # SigLIP 2 為圖文對齊編碼器，只做全圖分類（是否含窗），不定位；
    # weights 指向 Hugging Face 模型目錄（data/models/siglip2-base-patch16-224）。
    ModelSpec(
        id="siglip2-base",
        label="SigLIP 2 Base（全圖：是否含窗）",
        weights="siglip2-base-patch16-224",
        backend="siglip2",
        default_conf=0.5,
    ),
    # Laya Vision 為非生成式決策 VLM，用 noul（是非題）判斷是否含窗，不定位；
    # weights 指向本機 checkpoint 目錄（data/models/laya-vision）。
    # 注意：權重授權 CC BY-NC-SA 4.0（非商用）。
    ModelSpec(
        id="laya-vision",
        label="Laya Vision（全圖：是否含窗）",
        weights="laya-vision",
        backend="laya",
        default_conf=0.5,
    ),
)
