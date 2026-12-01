param(
    [string]$Data = "ml/yolo/dataset_v1/data.yaml",
    [string]$Model = "yolo26n.pt",
    [int]$Epochs = 100,
    [int]$Batch = 32,
    [int]$Device = 0,
    [string]$Name = "house_v1"
)

$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$yoloExecutable = Join-Path $projectRoot ".venv-yolo\Scripts\yolo.exe"
$runDirectory = Join-Path $projectRoot "runs\detect"
$yoloConfigDirectory = Join-Path $projectRoot "ml\yolo\.ultralytics"
$matplotlibConfigDirectory = Join-Path $projectRoot "ml\yolo\.matplotlib"

if (-not (Test-Path -LiteralPath $yoloExecutable)) {
    throw "YOLO environment not found: $yoloExecutable"
}

New-Item -ItemType Directory -Force -Path $runDirectory | Out-Null
New-Item -ItemType Directory -Force -Path $yoloConfigDirectory | Out-Null
New-Item -ItemType Directory -Force -Path $matplotlibConfigDirectory | Out-Null

$env:YOLO_CONFIG_DIR = $yoloConfigDirectory
$env:MPLCONFIGDIR = $matplotlibConfigDirectory

Push-Location $projectRoot
try {
    & $yoloExecutable detect train `
        "model=$Model" `
        "data=$Data" `
        "epochs=$Epochs" `
        "patience=20" `
        "imgsz=640" `
        "batch=$Batch" `
        "device=$Device" `
        "workers=4" `
        "cls_pw=0.25" `
        "save_period=10" `
        "seed=42" `
        "project=$runDirectory" `
        "name=$Name" `
        "exist_ok=True"
    $exitCode = $LASTEXITCODE
}
finally {
    Pop-Location
}

if ($exitCode -ne 0) {
    throw "YOLO training failed with exit code $exitCode"
}
