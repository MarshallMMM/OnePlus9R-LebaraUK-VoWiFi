<#
.SYNOPSIS
  一加 9R (LE2101 H.31) Lebara UK (23487) VoWiFi 基带 EFS 一键恢复/校验/回滚脚本。
.DESCRIPTION
  由于 SDX55M 在单次开机内连续执行过多 EfsTools 调用可能导致 diag_mhi_MDM 卡死，
  本脚本将 12 项已实测成功的 EFS 文件分成两批（每批 6 项），每次写完自动读回校验 SHA-256，
  并在 finally 中强制把 sys.usb.config 恢复为 adb。本脚本不会静默重启手机。
.EXAMPLE
  .\apply_efs.ps1 -VerifyOnly   # 只读校验手机当前 EFS 是否与成功配置一致
  .\apply_efs.ps1 -Batch 1      # 写入第 1 批（6 项），完成后手动重启
  .\apply_efs.ps1 -Batch 2      # 写入第 2 批（6 项），完成后手动重启
  .\apply_efs.ps1 -Rollback -Batch 1   # 回滚第 1 批到原厂 Common_Commercial
  .\apply_efs.ps1 -Rollback -Batch 2   # 回滚第 2 批到原厂 Common_Commercial
#>
[CmdletBinding()]
param(
  [ValidateSet(1, 2)]
  [int]$Batch = 1,
  [switch]$VerifyOnly,
  [switch]$Rollback,
  [string]$AdbPath = "adb",
  [string]$EfsToolsExe = "EfsTools.exe",
  [string]$ComPort = "COM3"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$WorkingDir = Join-Path $Root "efs_working"
$StockDir = Join-Path $Root "efs_stock_common"
$ManifestPath = Join-Path $WorkingDir "manifest.csv"

if (-not (Test-Path $AdbPath)) { throw "找不到 ADB: $AdbPath" }
if (-not (Test-Path $EfsToolsExe)) { throw "找不到 EfsTools: $EfsToolsExe" }
if (-not (Test-Path $ManifestPath)) { throw "找不到 manifest.csv: $ManifestPath" }

# 1. 安全门控检查（机型、版本、SIM1=23487）
$model = (& $AdbPath shell getprop ro.product.model).Trim()
$display = (& $AdbPath shell getprop ro.build.display.id).Trim()
$ota = (& $AdbPath shell getprop ro.build.version.ota).Trim()
$simOp = ((& $AdbPath shell getprop gsm.sim.operator.numeric).Trim() -split ",")[0]
$airplane = (& $AdbPath shell settings get global airplane_mode_on).Trim()

Write-Host "设备: model=$model | display=$display | ota=$ota"
Write-Host "卡1: op=$simOp | airplane_mode_on=$airplane"

if ($model -ne "LE2101") { throw "仅限 OnePlus 9R (LE2101)，当前: $model" }
if ($display -ne "LE2101_14.0.0.2401(EX01)") { throw "系统版本不匹配: $display" }
if ($ota -ne "LE2101_11.H.31_3310_202510311130") { throw "OTA 版本不匹配: $ota" }
if (-not $Rollback -and -not $VerifyOnly -and $simOp -ne "23487") {
  throw "卡槽 1 当前不是 23487（当前为 '$simOp'），中止写入！"
}

# 2. 读取清单并校验本地源文件 SHA-256
$rows = Import-Csv $ManifestPath
$srcDir = if ($Rollback) { $StockDir } else { $WorkingDir }
$stockMap = @{}
if ($Rollback) {
  Import-Csv (Join-Path $StockDir "manifest.csv") | ForEach-Object { $stockMap[$_.local_name] = $_.sha256.ToLower() }
}

if (-not $VerifyOnly) {
  $targets = $rows | Where-Object { [int]$_.batch -eq $Batch }
} else {
  $targets = $rows
}

foreach ($t in $targets) {
  $sp = Join-Path $srcDir $t.local_name
  if (-not (Test-Path $sp)) { throw "缺少本地文件: $sp" }
  $actual = (Get-FileHash $sp -Algorithm SHA256).Hash.ToLower()
  $expected = if ($Rollback) { $stockMap[$t.local_name] } else { $t.sha256.ToLower() }
  if ($actual -ne $expected) {
    throw "本地文件校验失败: $($t.local_name) ($actual != $expected)"
  }
}
Write-Host "本地源文件 SHA-256 校验全部通过 ($($targets.Count) 项)"

# 3. 准备独立临时 EfsTools 配置（指定 ComPort，不改动原始目录）
$etOrigDir = Split-Path $EfsToolsExe
$tmpDir = Join-Path $env:TEMP ("lebara_efs_" + [guid]::NewGuid().ToString("N").Substring(0,8))
New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null
$rbDir = Join-Path $tmpDir "rb"
New-Item -ItemType Directory -Force -Path $rbDir | Out-Null
Copy-Item -Path (Join-Path $etOrigDir "*") -Destination $tmpDir -Recurse -Force
$cfgFile = Join-Path $tmpDir "EfsTools.exe.config"
if (Test-Path $cfgFile) {
  $cfg = Get-Content $cfgFile -Raw
  $cfg = $cfg -replace 'port="COM\d+"', "port=`"$ComPort`""
  Set-Content -Path $cfgFile -Value $cfg -Encoding UTF8
}

$modeLabel = if ($VerifyOnly) { "只读校验" } elseif ($Rollback) { "回滚 Batch $Batch 到原厂" } else { "写入 Batch $Batch 成功配置" }
Write-Host "`n=== 开始: $modeLabel (端口: $ComPort) ==="

$allOk = $true
try {
  & $AdbPath shell "su -c 'setprop sys.usb.config diag,adb'" | Out-Null
  Start-Sleep -Seconds 3

  Push-Location $tmpDir
  foreach ($t in $targets) {
    $sp = Join-Path $srcDir $t.local_name
    $rp = Join-Path $rbDir $t.local_name
    Remove-Item $rp -ErrorAction SilentlyContinue

    if (-not $VerifyOnly) {
      .\EfsTools.exe writeFile -i $sp -o $t.efs_path 2>&1 | Out-Null
    }
    .\EfsTools.exe readFile -i $t.efs_path -o $rp 2>&1 | Out-Null

    if (Test-Path $rp) {
      $hSrc = (Get-FileHash $sp -Algorithm SHA256).Hash.ToLower()
      $hRb  = (Get-FileHash $rp -Algorithm SHA256).Hash.ToLower()
      $ok = ($hSrc -eq $hRb)
      $sz = (Get-Item $rp).Length
      $tag = if ($ok) { "OK  " } else { "DIFF" }
      Write-Host "$tag $($t.local_name.PadRight(34)) len=$sz"
      if (-not $ok) { $allOk = $false }
    } else {
      Write-Host "FAIL $($t.local_name.PadRight(34)) 无法读回（可能 COM3 卡死，请重启后再试）"
      $allOk = $false
    }
  }
  Pop-Location
}
finally {
  & $AdbPath shell "su -c 'setprop sys.usb.config adb'" | Out-Null
  Remove-Item -Path $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
  Write-Host "sys.usb.config 已恢复为 adb"
}

if ($allOk) {
  Write-Host "`n全部 $($targets.Count) 项校验通过！" -ForegroundColor Green
  if (-not $VerifyOnly) {
    if ($Batch -eq 1) {
      Write-Host "下一步：请手动重启一次手机，然后运行 .\apply_efs.ps1$(if($Rollback){' -Rollback'}) -Batch 2" -ForegroundColor Yellow
    } else {
      Write-Host "下一步：请手动重启一次手机；重启后 Magisk 03 模块会自动应用 CarrierConfig 与 Wi-Fi Calling 开关，再用 .\check_status.ps1 核验。" -ForegroundColor Yellow
    }
  }
} else {
  Write-Host "`n存在未通过项，请检查输出；若 COM3 卡死请手动重启手机后重试当前批次。" -ForegroundColor Red
  exit 1
}
