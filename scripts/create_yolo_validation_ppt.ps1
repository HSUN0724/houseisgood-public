$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $PSScriptRoot
Add-Type -AssemblyName System.Drawing
$inputDir = Join-Path $projectRoot 'runs\detect\external_validation_inputs'
$predictionDir = Join-Path $projectRoot 'runs\detect\external_validation_predictions'
$desktopDir = [Environment]::GetFolderPath('Desktop')
$baseOutput = Join-Path $desktopDir 'YOLO26n_外部驗證結果_完成版.pptx'

if (-not (Test-Path -LiteralPath $inputDir)) { throw "Input folder not found: $inputDir" }
if (-not (Test-Path -LiteralPath $predictionDir)) { throw "Prediction folder not found: $predictionDir" }

$rows = @(
    [ordered]@{ Id = '21826202'; Count = 4; Avg = '0.607'; Max = '0.8234'; Classes = 'window, door, light, cabinet' },
    [ordered]@{ Id = '21878312'; Count = 8; Avg = '0.601'; Max = '0.9387'; Classes = 'chair ×3, table, cabinet, window, bed, wardrobe' },
    [ordered]@{ Id = '21880715'; Count = 8; Avg = '0.616'; Max = '0.9286'; Classes = 'bed, wardrobe ×2, air conditioner, door, light ×2, chair' },
    [ordered]@{ Id = '21886559'; Count = 9; Avg = '0.688'; Max = '0.9438'; Classes = 'chair, bed, air conditioner, window ×2, curtain ×2, table ×2' },
    [ordered]@{ Id = '21889724'; Count = 5; Avg = '0.735'; Max = '0.9621'; Classes = 'bed, wardrobe, light, air conditioner, door' },
    [ordered]@{ Id = '21891436'; Count = 0; Avg = '—'; Max = '—'; Classes = '無偵測' }
)

$details = @{
    '21826202' = 'window 0.8234、door 0.7778、light 0.4742、cabinet 0.3539'
    '21878312' = 'chair 0.9387、chair 0.8646、table 0.6647、cabinet 0.5797、window 0.5756、bed 0.5059、chair 0.3554、wardrobe 0.3209'
    '21880715' = 'bed 0.9286、wardrobe 0.8671、wardrobe 0.8488、air conditioner 0.7970、door 0.4426、light 0.3865、chair 0.3335、light 0.3276'
    '21886559' = 'chair 0.9438、bed 0.9323、air conditioner 0.7968、window 0.7322、curtain 0.6603、table 0.6404、window 0.5537、table 0.4676、curtain 0.4635'
    '21889724' = 'bed 0.9621、wardrobe 0.8883、light 0.7822、air conditioner 0.7550、door 0.2849'
    '21891436' = '沒有偵測結果'
}

$classCounts = @(
    [ordered]@{ Name = 'chair'; Count = 5 },
    [ordered]@{ Name = 'bed'; Count = 4 },
    [ordered]@{ Name = 'window'; Count = 4 },
    [ordered]@{ Name = 'light'; Count = 4 },
    [ordered]@{ Name = 'wardrobe'; Count = 4 },
    [ordered]@{ Name = 'air conditioner'; Count = 3 },
    [ordered]@{ Name = 'door'; Count = 3 },
    [ordered]@{ Name = 'table'; Count = 3 },
    [ordered]@{ Name = 'cabinet'; Count = 2 },
    [ordered]@{ Name = 'curtain'; Count = 2 }
)

$navy = 0x0B1220
$slate = 0x1E293B
$muted = 0x64748B
$cyan = 0x22D3EE
$violet = 0xA78BFA
$white = 0xF8FAFC
$light = 0xE2E8F0
$green = 0x34D399
$orange = 0xF59E0B
$ppLayoutBlank = 12
$msoTextOrientationHorizontal = 1
$msoTrue = -1
$msoFalse = 0
$ppAlignLeft = 1
$ppAlignCenter = 2

function Add-Text {
    param(
        $Slide,
        [string]$Text,
        [double]$Left,
        [double]$Top,
        [double]$Width,
        [double]$Height,
        [double]$Size = 18,
        [int]$Color = $slate,
        [bool]$Bold = $false,
        [int]$Alignment = $ppAlignLeft
    )
    $shape = $Slide.Shapes.AddTextbox($msoTextOrientationHorizontal, $Left, $Top, $Width, $Height)
    $shape.TextFrame.MarginLeft = 0
    $shape.TextFrame.MarginRight = 0
    $shape.TextFrame.MarginTop = 0
    $shape.TextFrame.MarginBottom = 0
    $shape.TextFrame.WordWrap = $msoTrue
    $shape.TextFrame.VerticalAnchor = 1
    $shape.TextFrame.TextRange.Text = $Text
    $shape.TextFrame.TextRange.Font.Name = 'Microsoft JhengHei'
    $shape.TextFrame.TextRange.Font.Size = [single]$Size
    $shape.TextFrame.TextRange.Font.Bold = if ($Bold) { $msoTrue } else { $msoFalse }
    $shape.TextFrame.TextRange.Font.Color.RGB = $Color
    $shape.TextFrame.TextRange.ParagraphFormat.Alignment = $Alignment
    return $shape
}

function Add-Rule {
    param($Slide, [double]$Left, [double]$Top, [double]$Width, [int]$Color = $light)
    $line = $Slide.Shapes.AddShape(1, $Left, $Top, $Width, 2)
    $line.Fill.ForeColor.RGB = $Color
    $line.Line.Visible = $msoFalse
    return $line
}

function Add-ImageContain {
    param($Slide, [string]$Path, [double]$Left, [double]$Top, [double]$Width, [double]$Height, [string]$Alt)
    $bitmap = [System.Drawing.Image]::FromFile($Path)
    try {
        $ratio = $bitmap.Width / [double]$bitmap.Height
    } finally {
        $bitmap.Dispose()
    }
    $drawWidth = $Width
    $drawHeight = $drawWidth / $ratio
    if ($drawHeight -gt $Height) {
        $drawHeight = $Height
        $drawWidth = $drawHeight * $ratio
    }
    $drawLeft = $Left + (($Width - $drawWidth) / 2)
    $drawTop = $Top + (($Height - $drawHeight) / 2)
    $image = $Slide.Shapes.AddPicture($Path, $msoFalse, $msoTrue, $drawLeft, $drawTop, $drawWidth, $drawHeight)
    $image.AlternativeText = $Alt
    $image.Line.Visible = $msoTrue
    $image.Line.ForeColor.RGB = $light
    $image.Line.Weight = 1
    return $image
}

function Set-SlideBackground {
    param($Slide, [int]$Color = $white)
    $Slide.Background.Fill.ForeColor.RGB = $Color
    $Slide.Background.Fill.Solid()
}

function Add-Header {
    param($Slide, [string]$Title, [string]$Kicker = '')
    if ($Kicker) { Add-Text $Slide $Kicker.ToUpper() 56 30 840 20 10 $cyan $true | Out-Null }
    Add-Text $Slide $Title 56 54 850 44 28 $navy $true | Out-Null
    Add-Rule $Slide 56 112 848 $light | Out-Null
}

function Add-TableCellStyle {
    param($Cell, [int]$Fill, [int]$Color, [double]$Size, [bool]$Bold = $false)
    $Cell.Shape.Fill.ForeColor.RGB = $Fill
    $Cell.Shape.Fill.Solid()
    $Cell.Shape.TextFrame.MarginLeft = 8
    $Cell.Shape.TextFrame.MarginRight = 8
    $Cell.Shape.TextFrame.MarginTop = 4
    $Cell.Shape.TextFrame.MarginBottom = 4
    $Cell.Shape.TextFrame.VerticalAnchor = 3
    $Cell.Shape.TextFrame.TextRange.Font.Name = 'Microsoft JhengHei'
    $Cell.Shape.TextFrame.TextRange.Font.Size = [single]$Size
    $Cell.Shape.TextFrame.TextRange.Font.Color.RGB = $Color
    $Cell.Shape.TextFrame.TextRange.Font.Bold = if ($Bold) { $msoTrue } else { $msoFalse }
}

if (Test-Path -LiteralPath $baseOutput) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $baseOutput = Join-Path $desktopDir "YOLO26n_外部驗證結果-$stamp.pptx"
}

$ppt = $null
$presentation = $null
try {
    $ppt = New-Object -ComObject PowerPoint.Application.16
    $presentation = $ppt.Presentations.Add()
    $presentation.PageSetup.SlideWidth = 960
    $presentation.PageSetup.SlideHeight = 540

    # Slide 1: cover
    $slide = $presentation.Slides.Add($presentation.Slides.Count + 1, $ppLayoutBlank)
    Set-SlideBackground $slide $navy
    # PowerPoint COM color handling can vary by version; use a full-slide shape
    # with explicit BGR values so the exported cover reliably stays dark.
    $coverBg = $slide.Shapes.AddShape(1, 0, 0, 960, 540)
    $coverBg.Fill.ForeColor.RGB = 0x20120B
    $coverBg.Fill.Solid()
    $coverBg.Line.Visible = $msoFalse
    $coverBg.ZOrder(1)
    Add-Text $slide 'YOLO26n 外部圖片驗證' 64 132 820 72 42 0xFFFFFF $true | Out-Null
    Add-Text $slide '6 張資料庫房源照片的實際推論結果' 68 220 760 38 22 0xEED322 $false | Out-Null
    Add-Rule $slide 68 290 280 0xEED322 | Out-Null
    Add-Text $slide '模型：runs/detect/house_v1/weights/best.pt' 68 320 800 28 16 0xE8E2D9 $false | Out-Null
    Add-Text $slide '信心門檻：0.25  ·  測試日期：2026-10-07' 68 360 800 28 16 0xE8E2D9 $false | Out-Null
    Add-Text $slide 'External validation / inference-only check' 68 470 800 20 11 0xB8A394 $false | Out-Null

    # Slide 2: summary
    $slide = $presentation.Slides.Add($presentation.Slides.Count + 1, $ppLayoutBlank)
    Set-SlideBackground $slide $white
    Add-Header $slide '測試摘要' '01 / Overview'
    $kpis = @(
        @('6', '測試圖片'), @('34', '總偵測數'), @('0.648', '平均信心'), @('67.6%', '信心 ≥ 0.50')
    )
    $x = 64
    foreach ($kpi in $kpis) {
        Add-Text $slide $kpi[0] $x 150 180 54 34 $navy $true | Out-Null
        Add-Text $slide $kpi[1] $x 208 180 24 14 $muted $false | Out-Null
        Add-Rule $slide $x 246 160 $cyan | Out-Null
        $x += 210
    }
    Add-Text $slide '外部驗證的意義' 64 304 260 28 20 $navy $true | Out-Null
    Add-Text $slide '這 6 張照片來自資料庫，且房源 ID 不在既有 train / val / test 標註資料集內。這份結果用來觀察模型在未見過的圖片上的泛化表現。' 64 344 820 72 18 $slate $false | Out-Null
    Add-Text $slide '注意：圖片沒有 ground-truth 標註，因此這不是 precision、recall 或 mAP 評估。' 64 446 820 28 15 $orange $true | Out-Null

    # Slide 3: image-level table
    $slide = $presentation.Slides.Add($presentation.Slides.Count + 1, $ppLayoutBlank)
    Set-SlideBackground $slide $white
    Add-Header $slide '逐張圖片結果' '02 / Image-level results'
    $tableShape = $slide.Shapes.AddTable(7, 5, 56, 142, 848, 270)
    $table = $tableShape.Table
    $headers = @('房源 ID', '偵測數', '平均信心', '最高信心', '偵測到的類別')
    for ($c = 1; $c -le 5; $c++) {
        $table.Cell(1, $c).Shape.TextFrame.TextRange.Text = $headers[$c - 1]
        Add-TableCellStyle $table.Cell(1, $c) $navy $white 13 $true
    }
    $widths = @(125, 95, 120, 120, 388)
    for ($c = 1; $c -le 5; $c++) { $table.Columns.Item($c).Width = $widths[$c - 1] }
    for ($r = 0; $r -lt $rows.Count; $r++) {
        $values = @($rows[$r].Id, [string]$rows[$r].Count, $rows[$r].Avg, $rows[$r].Max, $rows[$r].Classes)
        for ($c = 0; $c -lt 5; $c++) {
            $cell = $table.Cell($r + 2, $c + 1)
            $cell.Shape.TextFrame.TextRange.Text = $values[$c]
            $fill = if ($r % 2 -eq 0) { 0xF8FAFC } else { 0xFFFFFF }
            Add-TableCellStyle $cell $fill $slate 11 ($c -eq 0)
        }
    }
    Add-Text $slide '21891436 沒有偵測結果；其餘 5 張圖片都有至少 4 個偵測。' 56 440 848 28 16 $muted $false | Out-Null

    # Slide 4: class distribution
    $slide = $presentation.Slides.Add($presentation.Slides.Count + 1, $ppLayoutBlank)
    Set-SlideBackground $slide $white
    Add-Header $slide '偵測類別分布' '03 / Class distribution'
    Add-Text $slide '本批 34 個偵測中，chair 出現最多；其餘類別集中在房間家具與基本設備。' 56 136 848 28 17 $slate $false | Out-Null
    $y = 188
    foreach ($item in $classCounts) {
        Add-Text $slide $item.Name 76 ($y - 3) 150 22 14 $slate $false | Out-Null
        $bar = $slide.Shapes.AddShape(1, 238, $y, ($item.Count * 90), 18)
        $bar.Fill.ForeColor.RGB = if ($item.Count -ge 4) { $cyan } else { $violet }
        $bar.Fill.Solid()
        $bar.Line.Visible = $msoFalse
        Add-Text $slide ([string]$item.Count) (250 + ($item.Count * 90)) ($y - 4) 40 24 14 $navy $true | Out-Null
        $y += 30
    }
    Add-Text $slide '資料只反映這 6 張外部圖片，不代表整個資料庫或 31 類別的真實分布。' 56 500 848 20 12 $muted $false | Out-Null

    # Slides 5-10: image comparison
    $slideNumber = 4
    foreach ($row in $rows) {
        $slide = $presentation.Slides.Add($presentation.Slides.Count + 1, $ppLayoutBlank)
        Set-SlideBackground $slide $white
        $slideNumber++
        Add-Header $slide "$($row.Id) 外部驗證" ("0$slideNumber / Image comparison")
        Add-Text $slide "$($row.Count) 個偵測  ·  平均信心 $($row.Avg)  ·  最高信心 $($row.Max)" 56 124 848 28 16 $slate $false | Out-Null
        $sourcePath = Join-Path $inputDir "$($row.Id)_001.jpg"
        $predictionPath = Join-Path $predictionDir "$($row.Id)_001.jpg"
        Add-Text $slide '資料庫原圖' 56 166 390 22 15 $muted $true | Out-Null
        Add-Text $slide 'YOLO26n 標註結果' 514 166 390 22 15 $muted $true | Out-Null
        Add-ImageContain $slide $sourcePath 56 194 390 250 "Database source image" | Out-Null
        Add-ImageContain $slide $predictionPath 514 194 390 250 "YOLO26n annotated result" | Out-Null
        Add-Text $slide $details[$row.Id] 56 468 848 34 12 $slate $false | Out-Null
    }

    $previewDir = Join-Path $predictionDir 'ppt_preview'
    if (Test-Path -LiteralPath $previewDir) { Remove-Item -LiteralPath $previewDir -Recurse -Force }
    New-Item -ItemType Directory -Path $previewDir -Force | Out-Null
    $presentation.SaveAs($baseOutput, 24)
    Write-Output "PPTX=$baseOutput"
    try {
        $presentation.Export($previewDir, 'PNG', 1280, 720)
        Write-Output "PREVIEW=$previewDir"
    } catch {
        Write-Warning "Preview export failed; the PPTX was already saved: $($_.Exception.Message)"
    }
}
finally {
    if ($presentation -ne $null) {
        try { $presentation.Close() } catch { Write-Warning "PowerPoint presentation close failed: $($_.Exception.Message)" }
    }
    if ($ppt -ne $null) {
        try { $ppt.Quit() } catch { Write-Warning "PowerPoint application close failed: $($_.Exception.Message)" }
    }
    foreach ($object in @($presentation, $ppt)) {
        if ($object -ne $null) { [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($object) }
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}

