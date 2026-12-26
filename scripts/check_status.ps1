<#
.SYNOPSIS
  一加 9R (LE2101) Lebara UK 23487 VoWiFi 只读状态检查脚本（不输出 IMEI/完整 IMSI/ICCID/手机号）。
#>
[CmdletBinding()]
param(
  [string]$AdbPath = "adb"
)
if (-not (Test-Path $AdbPath)) { throw "找不到 ADB: $AdbPath" }

$cmd = @'
echo "=== 基本状态 ==="
echo "model=$(getprop ro.product.model) ota=$(getprop ro.build.version.ota)"
echo "sim_state=$(getprop gsm.sim.state) op=$(getprop gsm.sim.operator.numeric) iso=$(getprop gsm.sim.operator.iso-country)"
echo "airplane=$(settings get global airplane_mode_on) net=$(getprop gsm.network.type)"
echo "vowifi_1=$(settings get global vowifi_call_status1) volte_1=$(settings get global volte_call_status1)"
echo "=== IMS / WFC 状态 ==="
dumpsys activity service TelephonyDebugService 2>/dev/null | awk '
  /^ *Phone: subId=/ {ok=0}
  /^ *mPhoneId=0 *$/ {ok=1}
  /^ *mPhoneId=1 *$/ {ok=0;pref=0}
  ok && /^ *(mImsRegistered|isWfcProvisionedOnDevice|isWfcEnabledByPlatform|isWfcEnabledByUser|isVolteEnabledByPlatform) *= *(true|false) *$/ { if(!seen[$1]++)print }
  /AccessNetworksManager-0:/ {pref=1}
  pref && /^ *ims: (WLAN|WWAN) *$/ {print;pref=0}
'
echo "=== 语音与 IWLAN 状态 ==="
dumpsys telephony.registry 2>/dev/null | grep -m 2 -E "mServiceState=|mCallState=" | head -n 2
echo "=== Magisk 03 开机日志末尾 ==="
tail -n 12 /data/adb/modules/le2101_lebara_vowifi/last_boot.log 2>/dev/null || echo "(no last_boot.log)"
'@

$cmd | & $AdbPath shell su
