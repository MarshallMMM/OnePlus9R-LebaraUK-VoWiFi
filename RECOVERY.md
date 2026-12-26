# 一加 9R（`LE2101` H.31）Lebara UK（`23487`）VoWiFi 成功档案与一键恢复文档

## 一、最终成功结果（2026-12-26 实机验证）

- **机型 / 系统**：OnePlus 9R `LE2101`，OxygenOS 14 `LE2101_14.0.0.2401(EX01)`，`LE2101_11.H.31_3310_202510311130`，Magisk `26.1`
- **卡身份**：`23487` / `gb` / `Lebara` / `Carrier ID 2564`（全程飞行模式 `1`，未改 IMEI）
- **验证状态**：
  - `mImsRegistered=true`
  - `mVoiceRegState=0(IN_SERVICE)`、`mDataRegState=0(IN_SERVICE)`、`getRilDataRadioTechnology=18(IWLAN)`
  - `registrationState=HOME`、`roamingType=NOT_ROAMING`、`ims: WLAN`、`mIsIwlanPreferred=true`
  - `isVolteEnabledByPlatform=true`、`isWfcEnabledByPlatform=true`、`isWfcEnabledByUser=true`、`isWfcProvisionedOnDevice=true`
  - 日志实测建立双向语音通道（`audioDirection=3`、`mCallState=2`）
- **真正根因**：
  - 并非一加 9R 白名单拦截，也不需要小米 `Profile2`（`0x41/0x42`）、`ID_FQDN` 或 `device_identity_enabled=TRUE`；
  - 之前反复报 `WiFi_Error08-Unable to connect` 的核心原因是**新购 eSIM 尚未完成英国号码分配/后端激活**。在分配英国号码并收到欢迎短信后，配合本档案的配置第一轮即注册成功（`14:15:05` 发起 `IKEv2` → `14:15:14.979` 注册成功）。

---

## 二、目录结构

- `efs_working\`（需用户自行从本机 `H.31` 固件提取并按表制备，公开仓库不重新分发厂商固件二进制）
- `efs_stock_common\`（需用户自行在写入前用 EfsTools 备份本机原厂文件，公开仓库不含本机备份）
- `magisk\03-Lebara087-Persist-v1.0.zip`：Android 侧开机自启 Magisk 模块（SHA-256: `3a0105739eb765c08e2689881e46dde9cd167128121dda0660473f3c73b229eb`）
- `apply_efs.ps1`：分批写入 / 只读校验 / 一键回滚 EFS 脚本（自动保护机型、版本、`23487`，结束强制恢复 `sys.usb.config=adb`）
- `check_status.ps1`：只读核验 VoWiFi / IMS / Magisk 状态脚本（不输出 IMEI、完整 IMSI、ICCID 或手机号）

---

## 三、已验证的 12 项基带 EFS 清单

| 批次 | 文件名 | EFS 路径 | 大小 | 来源/说明 |
|---:|---|---|---:|---|
| 1 | `IMS_enable` | `/nv/item_files/ims/IMS_enable` | 1 B | `01`（原厂 `00`） |
| 1 | `voice_domain_pref` | `/nv/item_files/modem/mmode/voice_domain_pref` | 1 B | `03` IMS PS Voice 优先（原厂 `00`） |
| 1 | `ue_based_cw` | `/nv/item_files/modem/mmode/ue_based_cw` | 2 B | `01 01`（原厂 `00 01`） |
| 1 | `overideconfig` | `/efsprofiles/overideconfig` | 3342 B | 原厂 3274B + `*enableRegistrationInLPM = 2` |
| 1 | `iwlan_s2b_config.xml` | `/data/iwlan_s2b_config.xml` | 4316 B | H.31 `UK_Vodafone` 改 `mnc015→087`、`pcscf 20/21`、节流 `5s` |
| 1 | `wifi_config` | `/nv/item_files/modem/mmode/wifi_config` | 11 B | H.31 `UK_Vodafone` |
| 2 | `IMSWifiDynamicConfig` | `/nv/item_files/ims/IMSWifiDynamicConfig` | 1024 B | H.31 `UK_Vodafone` |
| 2 | `qp_ims_service_enablement_config` | `/nv/item_files/ims/qp_ims_service_enablement_config` | 1024 B | H.31 `UK_Vodafone` |
| 2 | `qp_ims_reg_config_db` | `/nv/item_files/ims/qp_ims_reg_config_db` | 1024 B | H.31 `UK_Vodafone` |
| 2 | `qp_ims_common_config` | `/nv/item_files/ims/qp_ims_common_config` | 1024 B | H.31 `ROW_Commercial` |
| 2 | `RegistrationConfiguration` | `/nv/item_files/ims/RegistrationConfiguration` | 1024 B | H.31 `UK_Vodafone` |
| 2 | `ims_sip_config` | `/nv/item_files/ims/ims_sip_config` | 1024 B | H.31 `UK_Vodafone` |

> 注：`Profile2`（172B）和 `imshandoverconfig`（353B）保持**原厂默认**即可，无需修改。

---

## 四、一键恢复步骤（以后若切卡被基带刷新回退）

1. **确保 Android 侧 Magisk 模块已安装**：
   - 安装 `magisk\03-Lebara087-Persist-v1.0.zip`（模块 ID：`le2101_lebara_vowifi`）。
   - 该模块只在卡槽 1 为 `LOADED` 且运营商为 `23487` 时生效，开机自动补齐 `23487 ims` APN、打开 Wi-Fi Calling 开关（WLAN 优先）并施加非持久 `CarrierConfig` 覆盖（含 `epdg.epc.mnc087.mcc234.pub.3gppnetwork.org` 和 `[0, 1]` 优先级）。
2. **先只读检查当前 EFS 哪些项被刷新掉了**：
   ```powershell
   cd <repo-root>
   .\scripts\apply_efs.ps1 -VerifyOnly
   ```
3. **分两批恢复（每批 6 项，避免 SDX55M `diag_mhi_MDM` 卡死）**：
   ```powershell
   .\scripts\apply_efs.ps1 -Batch 1
   # 手动重启一次手机
   .\scripts\apply_efs.ps1 -Batch 2
   # 手动重启一次手机
   ```
4. **重启后确认状态**：
   ```powershell
   .\scripts\check_status.ps1
   ```
   确认 `mImsRegistered=true`、`ims: WLAN`、`mVoiceRegState=0(IN_SERVICE)`；若重启后刚连 Wi-Fi 尚未触发注册，手动开关一次 Wi-Fi（或飞行模式下重连英国出口热点）等待约 10–20 秒即可。

---

## 五、回滚方法（恢复原厂 `Common_Commercial`）

```powershell
cd <repo-root>
.\scripts\apply_efs.ps1 -Rollback -Batch 1
# 手动重启一次手机
.\scripts\apply_efs.ps1 -Rollback -Batch 2
# 手动重启一次手机
```
并在 Magisk 管理器中禁用或卸载 `03 Lebara UK 23487 VoWiFi (Persist)` 后重启，即可完整恢复 Android 侧与基带 EFS 的原厂状态。

---

## 六、日常使用提醒

1. **尽量保持飞行模式开 + 英国出口 Wi-Fi**：不要随意关闭飞行模式连国内基站，避免多 IMSI 卡身份从 `23487`（英国）切到 `20404`（荷兰 Vodafone）。
2. **`mcfg_autoselect_by_uim` 重启后会回到 `07`**：如果切卡或切换 eSIM Profile 触发了 `UNSOL_MCFG_REFRESH`，上述 12 项 EFS 会被基带刷新回 `Common_Commercial`，按第四节两批命令即可 2 分钟恢复。
3. **不要在单次开机内连续调用太多次 `EfsTools`**：如果出现 `Invalid response` 或 `READBACK_FAIL`，先手动重启一次手机再重跑当前批次即可。
4. **QTrace 诊断备忘（以后排障用）**：本次已打通 `0x4B 0x44 0x01 0x90`（`QSH_TRACE_MASKSET_SET`）开启 SDX55M 原生 `0x9D` QTrace；使用后记得发送关闭指令（`count=0` + `0x9004` `numItems=0` + `0x7D 0x05` `0` + `0x60 0`）以免残留日志掩码干扰 `COM3`。
