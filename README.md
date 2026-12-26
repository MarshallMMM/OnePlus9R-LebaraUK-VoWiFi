# Enabling Lebara UK (234-87) VoWiFi on an Uncertified OnePlus 9R (SDX55M): A Root-Cause Troubleshooting Study

> **Note on Anonymization**: All device- and subscriber-identifying information (IMEI, full IMSI, ICCID, MSISDN/phone number, ADB serial, local usernames, Wi-Fi SSID, and private host identifiers) has been redacted or generalized. Only the 5-digit public PLMN prefixes (`23487`, `20404`, `23415`) and public firmware/config identifiers are retained for reproducibility.

---

## Abstract

We document the end-to-end engineering investigation and verified resolution for enabling **Lebara UK (`234-87`, Carrier ID `2564`) Voice over Wi-Fi (VoWiFi / IWLAN)** on a rooted, regionally sold **OnePlus 9R (`LE2101`, OxygenOS 14 `H.31`, Qualcomm Snapdragon X55 external modem `SDX55M`)** operating overseas in Airplane Mode via an eUICC removable card. Starting from a completely silent stock profile (`Common_Commercial`, returning `QMI_ERR_INVALID_OPERATION` and initiating zero native IKEv2 traffic), we progressively unlocked Android `CarrierConfig` overrides, baseband IMS/IWLAN activation, LPM registration, and **on-device `0x9D` QTrace (`DIAG_QSH_TRACE_PAYLOAD_F`)** decoding using the exact build's `qdsp6m.qdb`. Although controlled matrices across UK exit nodes, `device_identity_enabled`, `ID_FQDN`, and Xiaomi 14 `Lebara_UK_Commercial` XML/`Profile2` variants all converged on an identical `WiFi_Error08-Unable to connect` (`errorcode=82`) rejection after `AUTH`, the true blocker turned out to be **incomplete backend eSIM activation (no assigned UK number)**. Once the line received its UK number and welcome SMS while preserving the `23487` identity, VoWiFi registered in under 10 seconds (`mImsRegistered=true`, `IN_SERVICE` on `IWLAN`, bidirectional voice `audioDirection=3`) **using only stock `H.31` components and a minimal 12-item EFS configuration—without IMEI modification or cross-device MBN injection**.

---

## 1. Introduction

### 1.1 Research Background

Virtual mobile network operators (MVNOs) such as **Lebara UK** (hosted on Vodafone UK infrastructure) increasingly issue eSIM profiles using a dedicated PLMN (`234-87`, `epdg.epc.mnc087.mcc234.pub.3gppnetwork.org`) rather than the host network's legacy PLMN (`234-15`). On uncertified regional Android handsets—particularly devices sold outside Europe whose stock baseband modem configuration (`MCFG_SW`) omits any explicit `234-87` entry—Wi-Fi Calling fails silently at multiple stacked layers:

1. **Android telephony / `CarrierConfig` gating** (hiding WFC switches, missing `ims` APN for `23487`, unset ePDG static address);
2. **Qualcomm modem EFS / MCFG policy gating** (falling back to `Common_Commercial` with `IMS_enable=00` and `voice_domain_pref=00`, blocking LPM registration);
3. **Multi-IMSI roaming pollution** (attaching to local cellular towers abroad can shift the eSIM identity from `23487` UK to `20404` Vodafone NL, causing `IKEv2/EAP-AKA` `AUTHENTICATION_FAILED`);
4. **Carrier backend provisioning** (newly purchased eSIMs downloaded abroad may not have completed UK-side number assignment or IMS/VoWiFi provisioning);
5. **Opaque baseband diagnostics** (on `SDX55M` and newer Qualcomm modems, critical `DS_IWLAN_S2B` / `DS_IPSEC` callbacks are emitted via tokenized `0x9D` QTrace rather than standard `0x79`/`0x99` F3 messages).

This document provides a reproducible troubleshooting record covering both the **device-side engineering fixes** and the **diagnostic methodology** (including turning on `0x9D` QTrace without QXDM).

### 1.2 Target Device & Environment (Anonymized)

| Field | Value (Sanitized) |
|---|---|
| Device Model | OnePlus 9R (`LE2101`, regional variant, boot slot `_b`) |
| OS / Display ID | OxygenOS 14 (`LE2101_14.0.0.2401(EX01)`, Android 14 / SDK 34) |
| OTA Build | `LE2101_11.H.31_3310_202510311130` |
| Baseband / Modem | Qualcomm `SDX55M` (`MPSS.HI.2.5-01066-SDX55_RMTEFS_PACK-1.5472.139`) |
| Root Framework | Magisk `26.1` (`26100`) |
| SIM / Profile | Lebara UK eSIM on removable eUICC card (PLMN `23487`, `gb`, Carrier ID `2564`) |
| Plan Acquisition | Confused.com deal, downloaded `2026-12-09`, no prior UK tower activation |
| Stock Active MBN | `OPLUS_EXP/Common/Commercial/mcfg_sw.mbn` (0 rows for `23487` in `qcril.db`) |
| Test Radio Mode | Airplane Mode ON (`1`), Wi-Fi routed via UK proxy exit |
| UK Egress Paths Tested | (A) UK VoWiFi-optimized residential airport node; (B) Dual-ISP UK NAT VPS (~300 ms RTT, 0% loss) |

### 1.3 Related Work & Reference Documentation

- **IETF RFC 7296**: *Internet Key Exchange Protocol Version 2 (IKEv2)* — separates EAP authentication completion (`EAP-Success`) from final `AUTH` and Child SA establishment. ([datatracker.ietf.org](https://datatracker.ietf.org/doc/html/rfc7296))
- **3GPP TS 31.102**: *Characteristics of the USIM application* — defines tag `0xDB` for successful 3G AKA authentication response. ([etsi.org](https://www.etsi.org/deliver/etsi_ts/131100_131199/131102/05.02.00_60/ts_131102v050200p.pdf))
- **Lebara UK Official Help**: eSIM activation expectations and Wi-Fi Calling / 4G Calling provisioning notices. ([eSIM Help](https://www.lebara.co.uk/en/help/esim.html), [Help Center](https://www.lebara.co.uk/en/help.html))
- **Qualcomm `qcom-log-collector`**: DIAG command IDs including `QTRACE_MASKSET_FILTER` (`0x9004`). ([github.com/qualcomm/qcom-log-collector](https://github.com/qualcomm/qcom-log-collector))
- **`lukejenkins/cellular` & `diagmunge`**: Qualcomm DIAG encapsulation guide (`0x98`, `0x99`, `0x9D`, `qdsp6m.qdb`) and exact wire format for `QSH_TRACE_MASKSET_SET` (`0x4B 0x44 0x01 0x90`). ([diag-encapsulations-and-oracles.md](https://github.com/lukejenkins/cellular/blob/main/diag-encapsulations-and-oracles.md), [diagmunge](https://github.com/lukejenkins/diagmunge))
- **`sbaresearch/mbn-mcfg-tools`**: Parsing and inspection of Qualcomm MCFG/MBN payloads (used only for offline extraction, not cross-device injection). ([github.com/sbaresearch/mbn-mcfg-tools](https://github.com/sbaresearch/mbn-mcfg-tools))
- **Community Report on `23487` vs `20404`**: Documents how attaching to mainland Chinese cellular towers flips Lebara UK eSIMs from `23487` to `20404` (`vf nl`), breaking WFC authentication. ([cmcm.fun/posts/ZFuY](https://cmcm.fun/posts/ZFuY))
- **`MddIdd/mdd-sim-gateway`**: Community discussions noting device-identity considerations on Lebara UK. ([github.com/MddIdd/mdd-sim-gateway](https://github.com/MddIdd/mdd-sim-gateway))

---

## 2. Prerequisites & Materials

### 2.1 Required Tools

- **Android SDK Platform Tools (`adb`)** with USB debugging and Root shell (`su`).
- **EfsTools `0.14`** (Windows, with complete `runtimes/` directory preserved) targeting the modem diagnostics COM port (`OPPO HS-USB MDM Diagnostics`).
- **Python 3.11+** for DEX generation, `qdsp6m.qdb` decompression, and `.qmdl` offline auditing.
- **On-device utilities (stock/rooted)**: `/vendor/bin/diag_mdlog`, `/system/bin/tcpdump`, `/system/bin/app_process`, and `/vendor/firmware_mnt/image/sdx55/qdsp6m.qdb` (matched by GUID to the running baseband).
- **Clean UK egress**: Wi-Fi hotspot routed through a stable UK residential/dual-ISP IP supporting **UDP 500 and UDP 4500** without drops.

### 2.2 Reference Firmware & Configuration Materials

- **Stock OnePlus 9R `H.31` MBNs** (pulled from `/data/vendor/modem_config/mcfg_sw/` and extracted offline):
  - `Common_Commercial.mbn` (stock active profile for unmatched `234-87`)
  - `ROW_Commercial.mbn` (source for `qp_ims_common_config`)
  - `UK_Vodafone.mbn` (source for `iwlan_s2b_config.xml` baseline and 5 IMS/Wi-Fi NV records)
- **Xiaomi 14 EEA `Lebara_UK_Commercial` MBN** (used **strictly as an offline parameter reference**, never injected directly due to attestation CA and MCFG header differences: Xiaomi offset value `7` / MCFG offset `8192` vs H.31 value `6` / MCFG offset `12288`).
- **Full Stock EFS Backup (`16/16` files)**: Captured from the clean `Common_Commercial` state with SHA-256 `manifest.csv` before applying the final configuration set.
- **Custom Magisk Module**: `03-Lebara087-Persist-v1.0.zip` (`le2101_lebara_vowifi`) containing a pure-Python-built `lebara087.jar` DEX helper, `service.sh`, `common.sh`, and `action.sh`.

---

## 3. System Architecture & Implementation

```mermaid
flowchart TD
    A["SIM1: Lebara UK (23487, subId resolved dynamically)"] --> B["Magisk 03 (le2101_lebara_vowifi)"]
    B --> C["Ensure 23487 'ims' APN (IPV4V6)"]
    B --> D["Enable WFC/VoLTE DB & global switches (mode=2 Wi-Fi Preferred)"]
    B --> E["Non-persistent CarrierConfig override (lebara087.jar)"]
    E --> F["ePDG FQDN: epdg.epc.mnc087.mcc234.pub.3gppnetwork.org"]
    F --> G["SDX55M Modem EFS (12 verified H.31-derived items)"]
    G --> H["Airplane Mode + UK Wi-Fi (UDP 500/4500)"]
    H --> I["IKEv2 + EAP-AKA -> mImsRegistered=true (IWLAN, IN_SERVICE)"]
```

### 3.1 Layer 1 — Android Persistence via Magisk (`03-Lebara087-Persist-v1.0.zip`)

The module executes `service.sh` at boot with strict safety guards (`uid==0`, slot 0 `LOADED`, `simOperator=="23487"`, dynamic `subId>0` parsed from `content://telephony/siminfo`). It never touches EFS during boot and cleanly reverts Android overrides when disabled/removed and rebooted.

1. **Missing `ims` APN**: Stock `telephony/carriers` contained Lebara entries only for `23415`, with zero rows for `23487`. The module idempotently inserts:
   - `name="Lebara ims"`, `numeric=23487`, `mcc=234`, `mnc=87`, `apn=ims`, `type=ims`, `protocol=IPV4V6`, `roaming_protocol=IPV4V6`, `carrier_enabled=1`.
2. **Wi-Fi Calling / VoLTE Switches**:
   - `siminfo`: `volte_vt_enabled=1`, `wfc_ims_enabled=1`, `wfc_ims_mode=2` (Wi-Fi Preferred), `wfc_ims_roaming_enabled=1`, `wfc_ims_roaming_mode=2`.
   - `settings global`: `vowifi_call_status1=1`, `volte_call_status1=1` (mirrors `*2` only if slot 1 is empty or also `23487`).
3. **Non-Persistent `CarrierConfig` Override** (`ICarrierConfigLoader.overrideConfig(subId, bundle, false)`):
   - Boolean keys set `true`: `carrier_volte_available_bool`, `carrier_wfc_ims_available_bool`, `carrier_default_wfc_ims_enabled_bool`, `carrier_default_wfc_ims_roaming_enabled_bool`, `carrier_wfc_supports_wifi_only_bool`, `editable_wfc_mode_bool`, `editable_wfc_roaming_mode_bool`.
   - Int keys set `2`: `carrier_default_wfc_ims_mode_int`, `carrier_default_wfc_ims_roaming_mode_int`.
   - IWLAN keys: `iwlan.epdg_static_address_string` and `iwlan.epdg_static_address_roaming_string` set to `epdg.epc.mnc087.mcc234.pub.3gppnetwork.org`; `iwlan.epdg_address_priority_int_array = [0, 1]`.

### 3.2 Layer 2 — Verified 12-Item Baseband EFS Configuration

All items are sourced exclusively from stock OnePlus 9R `H.31` MBNs or minimal single-field patches, written via `EfsTools` in **two batches of 6** (with SHA-256 readback verification after every write) and safely archived with 16 stock backups.

| Batch | Local Name | EFS Path | Size | Source / Modification |
|---:|---|---|---:|---|
| 1 | `IMS_enable` | `/nv/item_files/ims/IMS_enable` | 1 B | `01` (stock `00`) |
| 1 | `voice_domain_pref` | `/nv/item_files/modem/mmode/voice_domain_pref` | 1 B | `03` IMS PS Voice preferred (stock `00`) |
| 1 | `ue_based_cw` | `/nv/item_files/modem/mmode/ue_based_cw` | 2 B | `01 01` (stock `00 01`) |
| 1 | `overideconfig` | `/efsprofiles/overideconfig` | 3342 B | Stock 3274 B + `[Registration:RegistrationSettings]` `*enableRegistrationInLPM = 2` |
| 1 | `iwlan_s2b_config.xml` | `/data/iwlan_s2b_config.xml` | 4316 B | H.31 `UK_Vodafone`: `mnc015→mnc087`, `pcscf_attr` trimmed to `20`/`21`, `throttling_values=5s`, `level_throttling_disabled=TRUE` |
| 1 | `wifi_config` | `/nv/item_files/modem/mmode/wifi_config` | 11 B | H.31 `UK_Vodafone` |
| 2 | `IMSWifiDynamicConfig` | `/nv/item_files/ims/IMSWifiDynamicConfig` | 1024 B | H.31 `UK_Vodafone` |
| 2 | `qp_ims_service_enablement_config` | `/nv/item_files/ims/qp_ims_service_enablement_config` | 1024 B | H.31 `UK_Vodafone` |
| 2 | `qp_ims_reg_config_db` | `/nv/item_files/ims/qp_ims_reg_config_db` | 1024 B | H.31 `UK_Vodafone` |
| 2 | `qp_ims_common_config` | `/nv/item_files/ims/qp_ims_common_config` | 1024 B | H.31 `ROW_Commercial` |
| 2 | `RegistrationConfiguration` | `/nv/item_files/ims/RegistrationConfiguration` | 1024 B | H.31 `UK_Vodafone` |
| 2 | `ims_sip_config` | `/nv/item_files/ims/ims_sip_config` | 1024 B | H.31 `UK_Vodafone` |

> **Important Finding**: Stock `Profile2` (172 B) and stock `imshandoverconfig` (353 B, identical to `ROW_Commercial`) require **no modification**. Neither `device_identity_enabled=TRUE`, `ID_FQDN`, nor Xiaomi's `Profile2` (`0x41=02, 0x42=02`) is required.

### 3.3 Layer 3 — On-Device `0x9D` QTrace Diagnostic Pipeline (Without QXDM)

To inspect modem-internal `DS_IWLAN_S2B` / `DS_IPSEC` callbacks on `SDX55M`:
1. Pull `/vendor/firmware_mnt/image/sdx55/qdsp6m.qdb` (`\x7fQDB`, 16-byte GUID matching `diag_qsr4_guid_list_.xml`, 32-byte zero pad, zlib stream at offset `64` → ~30.9 MB text database with `<Content>`, `<MtraceContent>`, and `<QtraceStrContent>`).
2. Enable `0x9D` (`DIAG_QSH_TRACE_PAYLOAD_F`) via `/vendor/bin/diag_mdlog -m Diag_qtrace.cfg` using `0x4B 0x44 0x01 0x90` (`QSH_TRACE_MASKSET_SET`):
   - Wire payload: `u32le(3 + count) + u32le(1) + u32le(1) + u32le(count) + [u16le(ssid) + u16le(level)] * count` (strictly ascending `ssid`, ≤110 pairs per packet).
   - Accepted with response `4b44019000000000`; confirmed live decoding of `OTHER` client `0x9D 0x45` frames against `<MtraceContent>`.
3. Always terminate `diag_mdlog` with `kill -INT` (not `-k`) and push a disable `.cfg` (`count=0` for `0x9001`, `numItems=0` for `0x9004`, `0x7D 0x05` = `0`, `0x60 0`) to keep the USB `COM` port quiet.

---

## 4. Errors Encountered & Resolutions

| # | Symptom / Error | Root Cause | Resolution |
|---:|---|---|---|
| 1 | `qcril_qmi_imss` returned `ril_err: 54, qmi res: 70`; `ImsConfig` 66/27/26 returned `ret = 1` | Stock `Common_Commercial` MBN had `IMS_enable=00`, `voice_domain_pref=00` | Wrote `IMS_enable=01`, `voice_domain_pref=03`, `ue_based_cw=01 01` → `ril_err: 0, qmi res: 0` and `item 66` = `ret 0` |
| 2 | `02` Magisk helper (`Lab087.java`) silently exited with `Override not confirmed` | `SubscriptionManager.getSubscriptionId(0)` returns `-1` inside `app_process` on OxygenOS 14 | Rebuilt DEX (`lebara087.jar`) to accept dynamic `subId` from `content://telephony/siminfo` with `uid==0` and `op=="23487"` guards |
| 3 | DEX `VerifyError` / silent early exit during development | (a) Helper register clobber in `print_str`; (b) branch opcode `0x3b` (`if-gez`) used instead of `0x3d` (`if-lez`) | Fixed register allocation and changed branch opcode to `0x3d`; verified `UID: 0 → SUB: 2 → OP: 23487 → OVERRIDE_CALLED_OK` |
| 4 | `adb exec-out` corrupted SQLite binary (`qcril.db` grew from 180,224 B to 180,390 B) | Windows/ADB CRLF translation on stdout | Transferred binaries via `su -c "base64 ..."` and decoded locally |
| 5 | `EfsTools.exe` failed with missing `Microsoft.Win32.SystemEvents.dll` | Copied executable without `runtimes/` subdirectory | Copied complete `EfsTools-0.14` directory including `runtimes/` |
| 6 | `EfsTools` hung with `Critical error. Invalid response` / `Unsupported command response (153)` | (a) `SDX55M` `diag_mhi_MDM` channel wedges after ~10–14 consecutive calls in one boot; (b) leftover F3/QTrace streaming masks polluted `COM` responses | Kept batches ≤6 writes per boot, silenced Diag masks with `Diag_off.cfg` / `Diag_qtrace_off.cfg`, used `kill -INT` instead of `diag_mdlog -k`, and rebooted cleanly when wedged |
| 7 | `NekoBox` VPN (`tun0`) blocked VoWiFi traffic | Routed UIDs `0-99999` and set `::/0 unreachable` | Disabled `NekoBox`; used clean router/hotspot UK egress |
| 8 | `ims` stayed `WWAN` after writing only 5 minimal EFS items (`IMS_enable`, `voice_domain_pref`, `ue_based_cw`, `overideconfig_lpm2`, `iwlan_s2b_config.xml`) | Missing `UK_Vodafone` / `ROW` Wi-Fi & IMS NV records (`wifi_config`, `IMSWifiDynamicConfig`, `qp_ims_service_enablement_config`, `qp_ims_reg_config_db`, `qp_ims_common_config`, `RegistrationConfiguration`, `ims_sip_config`) | Applied the remaining verified items → `ims: WLAN` and native `IKEv2` resumed |
| 9 | Pure Xiaomi `iwlan_s2b_config.xml` (only `DH 14`) saw no UDP 500 reply (`WiFi_Error07`) | Lebara UK ePDG selects `aes-128 / hmac-sha1 / modp1024 (DH 2)` (also compounded by intermittent airport UDP 500 drops) | Retained `H.31` `UK_Vodafone` DH group list (`2`, `5`, `14`) |
| 10 | `cmd phone ims disable/enable -s 0` returned `WiFi_Error08` in 1 s with 0 UDP packets | Modem APN/PDN failure throttling cached the last failure | Used a clean reboot or `svc wifi disable/enable` after config updates and always verified traffic via `tcpdump` |
| 11 | Brief local cellular attach wiped all EFS modifications back to `Common_Commercial` | `mcfg_autoselect_by_uim` reverts to `07` on reboot; SIM/profile refresh triggered `UNSOL_MCFG_REFRESH` | Re-applied the 12 verified EFS items in two batches of 6 via `apply_efs.ps1` after taking a complete 16/16 stock backup |
| 12 | **Analytical error caught in peer review**: treating `v2e: len=44` as confirmed `EAP-Success` & claiming full backup with only 13 files | Ciphertext length alone cannot distinguish payload types without plaintext/QTrace; 13-file snapshot lacked 6 modified NV items | Documented the distinction strictly (`USIM AKA 0xDB` = directly observed; `EAP-Success` = length-consistent inference) and took a real 16/16 stock backup with SHA-256 `manifest.csv` |
| 13 | **Final core blocker**: `WiFi_Error08-Unable to connect` (`errorcode=82`, `ImsReasonInfo {1000, 4002}`) across all UK nodes and all XML/`Profile2` variants | **Incomplete carrier-side eSIM activation** (no UK phone number assigned yet) | Once the line completed initial activation, received its UK number and welcome SMS (retaining `23487`), the very next `IKEv2` attempt registered immediately (`mImsRegistered=true` in <10 s) |

---

## 5. Progression Summary

| Milestone | `qcril_qmi_imss` | `ims` Transport | `IKEv2` | `mImsRegistered` |
|---|---|---|---|---|
| Stock `Common_Commercial` | `ril_err: 54, qmi res: 70` | `WWAN` | None | `false` |
| + `IMS_enable=01`, `voice_domain_pref=03`, `ue_based_cw=01 01` | `ril_err: 0, qmi res: 0` | `WWAN` | None | `false` |
| + `UK_Vodafone`/`ROW` IMS NV + `iwlan_s2b_vf087_p20.xml` | `0 / 0` | `WLAN` | None (LPM gated) | `false` |
| + `*enableRegistrationInLPM = 2` (before UK number assigned) | `0 / 0` | `WLAN` | Reaches `AUTH` → `WiFi_Error08 (82)` | `false` |
| After UK number assigned + welcome SMS (clean `23487`, exact 12-item EFS + Magisk `03`) | `0 / 0` | **`WLAN` (`HOME`)** | **Completed (<10 s)** | **`true` (`IN_SERVICE`, `mCallState=2`)** |

---

## 6. Operational Notes & Best Practices

1. **Keep Airplane Mode ON (`1`) abroad**: Prevents the multi-IMSI eSIM from drifting from `23487` (UK) to `20404` (Vodafone NL).
2. **Avoid unnecessary SIM / profile switching**: Because `mcfg_autoselect_by_uim` resets to `07` on reboot, triggering `UNSOL_MCFG_REFRESH` resets modem EFS back to `Common_Commercial` (`IMS_enable=00`). Keep the 12-item archive and `apply_efs.ps1` handy for 2-minute recovery.
3. **Never batch too many `EfsTools` commands in one boot**: Split writes into ≤6 items per reboot, always verify SHA-256 readback, and always restore `sys.usb.config=adb` inside a `finally` block.
4. **Clean up Diag masks after any capture**: Terminate `diag_mdlog` with `kill -INT` (not `-k`) and apply a disable mask `.cfg`.
5. **GPS spoofing note**: GPS spoofing was **not** required on this rooted Android setup once `CarrierConfig` and modem EFS overrides were active.

---

## 7. Key Breakthroughs

1. **Zero-IMEI-Modification, Stock-MBN-Only Solution**: Achieved full Lebara UK (`23487`) VoWiFi and bidirectional voice on an officially unlisted regional handset (`LE2101`) using strictly stock `H.31` MBN payloads and standard Android APIs—without injecting third-party MBNs or modifying hardware identifiers.
2. **Minimal Verified 12-Item EFS Set + Dynamic Magisk Persistence**: Isolated the exact Android/EFS delta required (proving Xiaomi `Profile2` `0x41/0x42`, `ID_FQDN`, and `device_identity_enabled=TRUE` are unnecessary) and packaged a self-contained, SIM-guarded Magisk module (`le2101_lebara_vowifi`) plus a two-batch PowerShell apply/verify/rollback toolkit.
3. **On-Device `0x9D` QTrace Capture on `SDX55M` Without QXDM**: Demonstrated `0x4B 0x44 0x01 0x90` (`QSH_TRACE_MASKSET_SET`) working directly via stock `/vendor/bin/diag_mdlog`, returning `4b44019000000000` and decoding real `0x9D 0x45` trace frames against the exact firmware's `qdsp6m.qdb` `<MtraceContent>`.
4. **Separating Client Faults from Carrier Activation State**: Proved via controlled matrix testing (multiple UK IPs, multiple IKE/ESP/Profile2 variants, and modem-side diagnostics) that persistent `WiFi_Error08` after `USIM AKA 0xDB` can stem purely from **incomplete backend eSIM activation**, not handset incompatibility.

---

## 8. Conclusion

Enabling VoWiFi for an MVNO with a dedicated PLMN (`234-87`) on an uncertified regional Qualcomm device requires clearing every layer in sequence: Android `CarrierConfig` & APN gating, modem IMS/IWLAN & LPM EFS gating, multi-IMSI identity preservation (`23487` vs `20404`), and **carrier-side activation/provisioning**. Most critically, rigorous peer review and controlled experimentation prevented chasing phantom client-side parameters—once the eSIM received its UK phone number and welcome SMS, the minimal stock-derived configuration brought Lebara UK VoWiFi online immediately with verified `IN_SERVICE` voice and data over `IWLAN`.

---

## Disclaimer

This document is for technical troubleshooting, interoperability research, and personal device configuration on hardware and SIM subscriptions you own. Always back up original EFS files before modifying modem NV items, comply with carrier terms and applicable local laws, and never publish subscriber/device identifiers or raw diagnostic captures containing sensitive data.
