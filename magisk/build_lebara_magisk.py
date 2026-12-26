import struct, hashlib, zlib, zipfile, io, os
from collections import defaultdict

def pack(f, *a): return struct.pack('<' + f, *a)
def uleb(v): return bytes([(v & 127) | 128]) + uleb(v >> 7) if v >= 128 else bytes([v])

def build_dex():
    """
    LabDbg.main(String[] args):
      Guards:
        1. Process.myUid() == 0
        2. TelephonyManager.getDefault().getSimOperatorNumericForPhone(0).equals("23487")
        3. args.length >= 1 && Integer.parseInt(args[0]) > 0
      Action:
        Calls ICarrierConfigLoader.overrideConfig(subId, bundle, false) (non-persistent).
    """
    S = 'Ljava/lang/String;'; V = 'V'; I = 'I'; Z = 'Z'
    T = 'Landroid/telephony/TelephonyManager;'
    INT = 'Ljava/lang/Integer;'
    B = 'Landroid/os/PersistableBundle;'; IB = 'Landroid/os/IBinder;'
    C = 'Lcom/android/internal/telephony/ICarrierConfigLoader;'
    M = 'LLabDbg;'; O = 'Ljava/lang/Object;'
    PS = 'Ljava/io/PrintStream;'; SYS = 'Ljava/lang/System;'

    texts = set(); types = {M, O, '[' + S, '[I'}; methods = set(); protos = set(); fields = set()
    def ref(cls, name, ret, *args):
        if isinstance(methods, list):
            return cls, name, (ret, args)
        types.update([cls, ret, *args]); p = (ret, args)
        m = cls, name, p
        methods.add(m); protos.add(p); texts.add(name)
        return m
    def fref(cls, name, ftype):
        types.update([cls, ftype]); texts.add(name)
        f = cls, name, ftype
        fields.add(f)
        return f

    main = ref(M, 'main', V, '[' + S)
    f_out = fref(SYS, 'out', PS)
    m_println_s = ref(PS, 'println', V, S)
    m_println_i = ref(PS, 'println', V, I)
    m_myuid = ref('Landroid/os/Process;', 'myUid', I)
    m_parseint = ref(INT, 'parseInt', I, S)
    m_gettm = ref(T, 'getDefault', T)
    m_getop = ref(T, 'getSimOperatorNumericForPhone', S, I)
    m_eq = ref(S, 'equals', Z, O)
    m_getsvc = ref('Landroid/os/ServiceManager;', 'getService', IB, S)
    m_asint = ref(C[:-1] + '$Stub;', 'asInterface', C, IB)
    m_binit = ref(B, '<init>', V)
    m_putb = ref(B, 'putBoolean', V, S, Z)
    m_puts = ref(B, 'putString', V, S, S)
    m_putia = ref(B, 'putIntArray', V, S, '[I')
    m_puti = ref(B, 'putInt', V, S, I)
    m_ovr = ref(C, 'overrideConfig', V, I, B, Z)

    def emit():
        ins = []
        # Registers: v0..v7 locals, v8 = args (String[])
        def invoke(kind, m, *rs):
            assert len(rs) <= 4
            ins.extend([kind + (len(rs) << 12), method_id[m], sum(r << (4 * i) for i, r in enumerate(rs))])
        def result(r, obj=False): ins.append(10 + (2 if obj else 0) + (r << 8))
        def const(r, v): ins.append(0x12 + (r << 8) + ((v & 0xf) << 12))
        def string(r, s):
            texts.add(s); ins.extend([0x1a + (r << 8), sid.get(s, 0)])
        def sget_obj(r, f): ins.extend([0x62 + (r << 8), field_id[f]])
        def print_str(s):
            sget_obj(7, f_out); string(6, s); invoke(0x6e, m_println_s, 7, 6)
        def print_reg_s(r):
            sget_obj(7, f_out); invoke(0x6e, m_println_s, 7, r)
        def print_reg_i(r):
            sget_obj(7, f_out); invoke(0x6e, m_println_i, 7, r)
        def branch_eqz(r):
            idx = len(ins); ins.extend([0x38 + (r << 8), 0]); return idx
        def branch_nez(r):
            idx = len(ins); ins.extend([0x39 + (r << 8), 0]); return idx
        def branch_lez(r):
            idx = len(ins); ins.extend([0x3d + (r << 8), 0]); return idx

        fixups = []
        # Guard 1: uid == 0
        invoke(0x71, m_myuid); result(3)
        print_str('UID:'); print_reg_i(3)
        fixups.append(branch_nez(3))

        # Guard 2: args.length >= 1
        ins.append(0x21 + (8 << 12) + (6 << 8))  # array-length v6, v8 (0x8621)
        fixups.append(branch_eqz(6))

        # Parse subId = Integer.parseInt(args[0]) -> v1
        const(0, 0)
        ins.extend([0x46 + (6 << 8), 0x0008])  # aget-object v6, v8, v0
        invoke(0x71, m_parseint, 6); result(1)
        print_str('SUB:'); print_reg_i(1)
        fixups.append(branch_lez(1))

        # Guard 3: slot 0 operator == "23487"
        invoke(0x71, m_gettm); result(2, True)
        invoke(0x6e, m_getop, 2, 0); result(5, True)
        print_str('OP:'); print_reg_s(5)
        string(4, '23487')
        invoke(0x6e, m_eq, 4, 5); result(6)
        fixups.append(branch_eqz(6))

        # Fetch carrier_config binder
        string(4, 'carrier_config')
        invoke(0x71, m_getsvc, 4); result(2, True)
        fixups.append(branch_eqz(2))
        invoke(0x71, m_asint, 2); result(2, True)
        fixups.append(branch_eqz(2))

        # Build PersistableBundle
        ins.extend([0x0322, tid[B]]); invoke(0x70, m_binit, 3)
        const(5, 1)
        for k in (
            'carrier_volte_available_bool',
            'carrier_wfc_ims_available_bool',
            'carrier_default_wfc_ims_enabled_bool',
            'carrier_default_wfc_ims_roaming_enabled_bool',
            'carrier_wfc_supports_wifi_only_bool',
            'editable_wfc_mode_bool',
            'editable_wfc_roaming_mode_bool',
        ):
            string(4, k); invoke(0x6e, m_putb, 3, 4, 5)
        const(5, 2)
        for k in ('carrier_default_wfc_ims_mode_int', 'carrier_default_wfc_ims_roaming_mode_int'):
            string(4, k); invoke(0x6e, m_puti, 3, 4, 5)
        string(5, 'epdg.epc.mnc087.mcc234.pub.3gppnetwork.org')
        for k in ('iwlan.epdg_static_address_string', 'iwlan.epdg_static_address_roaming_string'):
            string(4, k); invoke(0x6e, m_puts, 3, 4, 5)
        string(4, 'iwlan.epdg_address_priority_int_array')
        # filled-new-array {v0 (=0), v6 (=1)} -> [0, 1]
        const(6, 1)
        ins.extend([0x2024, tid['[I'], 0x60]); result(5, True)
        invoke(0x6e, m_putia, 3, 4, 5)

        print_str('CALLING_OVERRIDE_NON_PERSISTENT')
        invoke(0x72, m_ovr, 2, 1, 3, 0)
        print_str('OVERRIDE_CALLED_OK')

        end_idx = len(ins)
        ins.append(14)  # return-void
        for fx in fixups:
            ins[fx + 1] = end_idx - fx
        return ins

    sid = {}; method_id = defaultdict(int); field_id = defaultdict(int); tid = defaultdict(int)
    emit()
    def short(p): return ''.join('L' if t[0] in '[L' else t for t in (p[0], *p[1]))
    strings = sorted(texts | types | set(map(short, protos)))
    sid = {k: i for i, k in enumerate(strings)}
    types_s = sorted(types); tid = {k: i for i, k in enumerate(types_s)}
    protos_s = sorted(protos); pid = {k: i for i, k in enumerate(protos_s)}
    fields_s = sorted(fields); field_id = {k: i for i, k in enumerate(fields_s)}
    methods_s = sorted(methods, key=lambda m: (m[0], m[1], pid[m[2]]))
    method_id = {k: i for i, k in enumerate(methods_s)}
    code = emit()

    ns, nt, np, nf, nm = map(len, (strings, types_s, protos_s, fields_s, methods_s))
    so = 112; to = so + 4 * ns; po = to + 4 * nt; fo = po + 12 * np; mo = fo + 8 * nf; cl = mo + 8 * nm; do = cl + 32
    b = bytearray(do)
    locations = [(0, 1, 0), (1, ns, so), (2, nt, to), (3, np, po), (4, nf, fo), (5, nm, mo), (6, 1, cl)]
    def pad(): b.extend(bytes((-len(b)) % 4))
    locations.append((0x2002, ns, do))
    for i, s in enumerate(strings):
        struct.pack_into('<I', b, so + 4 * i, len(b))
        b.extend(uleb(len(s)) + s.encode('ascii') + b'\0')
    for i, t in enumerate(types_s): struct.pack_into('<I', b, to + 4 * i, sid[t])
    lists = sorted({a for r, a in protos_s if a})
    pad(); locations.append((0x1001, len(lists), len(b))); lp = {(): 0}
    for a in lists:
        pad(); lp[a] = len(b)
        b.extend(pack('I' + 'H' * len(a), len(a), *(tid[k] for k in a)))
    for i, p in enumerate(protos_s): struct.pack_into('<III', b, po + 12 * i, sid[short(p)], tid[p[0]], lp[p[1]])
    for i, (c, n, ft) in enumerate(fields_s): struct.pack_into('<HHI', b, fo + 8 * i, tid[c], tid[ft], sid[n])
    for i, (c, n, p) in enumerate(methods_s): struct.pack_into('<HHI', b, mo + 8 * i, tid[c], pid[p], sid[n])
    pad(); co = len(b); locations.append((0x2001, 1, co))
    # registers_size=9 (v0..v8), ins_size=1 (v8=args), outs_size=4, tries_size=0
    b.extend(pack('HHHHII', 9, 1, 4, 0, 0, len(code)) + pack('H' * len(code), *code))
    cd = len(b); locations.append((0x2000, 1, cd))
    b.extend(bytes([0, 0, 1, 0]) + uleb(method_id[main]) + uleb(9) + uleb(co))
    struct.pack_into('<8I', b, cl, tid[M], 17, tid[O], 0, 0xffffffff, 0, cd, 0)
    pad(); mp = len(b); locations.append((0x1000, 1, mp))
    b.extend(pack('I', len(locations)))
    for kind, n, off in locations: b.extend(pack('HHII', kind, 0, n, off))
    b[:8] = b'dex\n035\0'
    struct.pack_into('<20I', b, 32, len(b), 112, 0x12345678, 0, 0, mp, ns, so, nt, to, np, po, nf, fo, nm, mo, 1, cl, len(b) - do, do)
    b[12:32] = hashlib.sha1(b[32:]).digest()
    struct.pack_into('<I', b, 8, zlib.adler32(b[12:]))
    return bytes(b)

def make_jar_bytes(dex_bytes):
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, 'w', zipfile.ZIP_DEFLATED) as z:
        zi = zipfile.ZipInfo('classes.dex', date_time=(2026, 12, 26, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(zi, dex_bytes)
    return bio.getvalue()

MODULE_PROP = """id=le2101_lebara_vowifi
name=03 Lebara UK 23487 VoWiFi (Persist)
version=1.0
versionCode=1
author=Local 9R lab
description=Boot-persist non-persistent CarrierConfig override, Wi-Fi Calling switches (Wi-Fi Preferred), and 23487 ims APN on OnePlus 9R H.31. Active only when slot 0 is 23487. Disable/remove and reboot to revert.
"""

COMMON_SH = """#!/system/bin/sh
# Shared helpers for Lebara UK 23487 VoWiFi persistence (LE2101 H.31).
# Never logs IMEI, full IMSI, ICCID, or phone numbers.

sim0_is_23487() {
  [ "$(getprop gsm.sim.state | cut -d, -f1)" = "LOADED" ] &&
  [ "$(getprop gsm.sim.operator.numeric | cut -d, -f1)" = "23487" ]
}

find_lebara_subid() {
  content query --uri content://telephony/siminfo --where "sim_id=0 AND mcc_string='234' AND mnc_string='87'" --projection _id 2>/dev/null |
    sed -n 's/.*_id=\\([0-9][0-9]*\\).*/\\1/p' | head -n 1
}

ensure_ims_apn() {
  existing=$(content query --uri content://telephony/carriers --where "numeric='23487' AND type='ims'" --projection _id 2>/dev/null | grep -c '^Row:')
  if [ "${existing:-0}" -eq 0 ]; then
    content insert --uri content://telephony/carriers \\
      --bind name:s:"Lebara ims" \\
      --bind numeric:s:23487 \\
      --bind mcc:s:234 \\
      --bind mnc:s:87 \\
      --bind apn:s:ims \\
      --bind type:s:ims \\
      --bind protocol:s:IPV4V6 \\
      --bind roaming_protocol:s:IPV4V6 \\
      --bind carrier_enabled:i:1 >/dev/null 2>&1
    echo "APN: inserted 23487 ims APN"
  else
    echo "APN: 23487 ims APN already present ($existing)"
  fi
}

ensure_wfc_switches() {
  sub_id="$1"
  [ -n "$sub_id" ] || return 1
  content update --uri content://telephony/siminfo --where "_id=${sub_id}" \\
    --bind volte_vt_enabled:i:1 \\
    --bind wfc_ims_enabled:i:1 \\
    --bind wfc_ims_mode:i:2 \\
    --bind wfc_ims_roaming_enabled:i:1 \\
    --bind wfc_ims_roaming_mode:i:2 >/dev/null 2>&1
  # Slot 0 global flags (OOS 14)
  settings put global vowifi_call_status1 1 >/dev/null 2>&1
  settings put global volte_call_status1 1 >/dev/null 2>&1
  # Only touch *2 if slot 1 is empty or also 23487
  s1_op=$(getprop gsm.sim.operator.numeric | cut -d, -f2)
  if [ -z "$s1_op" ] || [ "$s1_op" = "23487" ]; then
    settings put global vowifi_call_status2 1 >/dev/null 2>&1
    settings put global volte_call_status2 1 >/dev/null 2>&1
  fi
  echo "WFC: enabled switches for subId=${sub_id} (mode=2 Wi-Fi Preferred)"
}

apply_override() {
  sub_id="$1"
  jar="$MODDIR/lebara087.jar"
  [ -r "$jar" ] || { echo "ERR: missing $jar"; return 1; }
  CLASSPATH="$jar" /system/bin/app_process / LabDbg "$sub_id"
}

check_override() {
  dumpsys carrier_config 2>/dev/null | awk '/^Phone Id = 0/{yes=1;next} /^Phone Id = /{yes=0} yes && /(^ *mOverrideConfigs *:|^ *(carrier_volte_available_bool|carrier_wfc_ims_available_bool|editable_wfc_mode_bool|carrier_default_wfc_ims_mode_int|iwlan\.epdg_address_priority_int_array|iwlan\.epdg_static_address(_roaming)?_string) *=)/ {print}'
}

show_ims_status() {
  dumpsys activity service TelephonyDebugService 2>/dev/null | awk '
    /^ *Phone: subId=/ {ok=0}
    /^ *mPhoneId=0 *$/ {ok=1}
    /^ *mPhoneId=1 *$/ {ok=0;pref=0}
    ok && /^ *(mImsRegistered|isWfcProvisionedOnDevice|isWfcEnabledByPlatform|isWfcEnabledByUser|isVolteEnabledByPlatform) *= *(true|false) *$/ { if(!seen[$1]++)print }
    /AccessNetworksManager-0:/ {pref=1}
    pref && /^ *ims: (WLAN|WWAN) *$/ {print;pref=0}
  '
}
"""

SERVICE_SH = """#!/system/bin/sh
MODDIR=${0%/*}
LOG="$MODDIR/last_boot.log"
. "$MODDIR/common.sh" || exit 0

exec >"$LOG" 2>&1
echo "=== $(date -u '+%Y-%m-%dT%H:%M:%SZ') le2101_lebara_vowifi service.sh start ==="

# Wait for boot completed (max 90s)
i=0
while [ "$(getprop sys.boot_completed)" != "1" ] && [ "$i" -lt 45 ]; do
  sleep 2; i=$((i+1))
done
echo "boot_completed=$(getprop sys.boot_completed) (waited $((i*2))s)"

# Wait for carrier_config service (max 60s)
i=0
while ! service check carrier_config 2>/dev/null | grep -q "found" && [ "$i" -lt 30 ]; do
  sleep 2; i=$((i+1))
done
echo "carrier_config ready (waited $((i*2))s)"

# Wait for Lebara 23487 on slot 0 (max 90s)
i=0
while ! sim0_is_23487 && [ "$i" -lt 30 ]; do
  sleep 3; i=$((i+1))
done
if ! sim0_is_23487; then
  echo "SKIP: slot 0 is not LOADED 23487 (state=$(getprop gsm.sim.state | cut -d, -f1), op=$(getprop gsm.sim.operator.numeric | cut -d, -f1))"
  exit 0
fi

# Wait briefly for SubscriptionInfo row
i=0
SUB_ID=""
while [ -z "$SUB_ID" ] && [ "$i" -lt 15 ]; do
  SUB_ID=$(find_lebara_subid)
  [ -n "$SUB_ID" ] && break
  sleep 2; i=$((i+1))
done
if [ -z "$SUB_ID" ]; then
  echo "SKIP: could not resolve subId for slot 0 23487"
  exit 0
fi
echo "Resolved slot 0 23487 subId=${SUB_ID}"

# 1. Ensure ims APN exists
ensure_ims_apn

# 2. Ensure Wi-Fi Calling / VoLTE switches enabled
ensure_wfc_switches "$SUB_ID"

# 3. Apply non-persistent CarrierConfig override (idempotent)
apply_override "$SUB_ID"

sleep 3
# Re-ensure WFC switch after CarrierConfig change event
ensure_wfc_switches "$SUB_ID"

echo "=== Override summary ==="
check_override
echo "=== IMS status ==="
show_ims_status
echo "=== done ==="
"""

ACTION_SH = """#!/system/bin/sh
MODDIR=${0%/*}
. "$MODDIR/common.sh" || exit 1

echo "=== Lebara UK 23487 VoWiFi Status / Re-apply ==="
if ! sim0_is_23487; then
  echo "STOP: slot 0 is not LOADED 23487."
  exit 1
fi
SUB_ID=$(find_lebara_subid)
if [ -z "$SUB_ID" ]; then
  echo "STOP: could not resolve subId for slot 0 23487."
  exit 1
fi
echo "Active slot 0 subId=${SUB_ID}"
ensure_ims_apn
ensure_wfc_switches "$SUB_ID"
apply_override "$SUB_ID"
sleep 3
echo "--- CarrierConfig (slot 0) ---"
check_override
echo "--- IMS / WFC ---"
show_ims_status
"""

CUSTOMIZE_SH = """SKIPUNZIP=0
ui_print "- Installing 03 Lebara UK 23487 VoWiFi (Persist)"
ui_print "- Note: Modem EFS changes are NOT modified by this module."
ui_print "- Active only when slot 0 SIM operator is 23487."
set_perm "$MODPATH/service.sh" 0 0 0755
set_perm "$MODPATH/action.sh" 0 0 0755
set_perm "$MODPATH/common.sh" 0 0 0755
set_perm "$MODPATH/lebara087.jar" 0 0 0644
"""

UPDATE_BINARY = """#!/sbin/sh
#################
# Initialization
#################
umask 022
ui_print() { echo "$1"; }
OUTFD=$2
ZIPFILE=$3
. /data/adb/magisk/util_functions.sh
install_module
exit 0
"""

UPDATER_SCRIPT = "#MAGISK\n"

jar_bytes = make_jar_bytes(build_dex())
out_zip = os.path.join(os.path.dirname(__file__), '03-Lebara087-Persist-v1.0.zip')
os.makedirs(os.path.dirname(out_zip), exist_ok=True)

files = [
    ('META-INF/com/google/android/update-binary', UPDATE_BINARY.replace('\r\n', '\n').encode('utf-8'), 0o755),
    ('META-INF/com/google/android/updater-script', UPDATER_SCRIPT.encode('utf-8'), 0o644),
    ('module.prop', MODULE_PROP.replace('\r\n', '\n').encode('utf-8'), 0o644),
    ('customize.sh', CUSTOMIZE_SH.replace('\r\n', '\n').encode('utf-8'), 0o644),
    ('skip_mount', b'', 0o644),
    ('common.sh', COMMON_SH.replace('\r\n', '\n').encode('utf-8'), 0o755),
    ('service.sh', SERVICE_SH.replace('\r\n', '\n').encode('utf-8'), 0o755),
    ('action.sh', ACTION_SH.replace('\r\n', '\n').encode('utf-8'), 0o755),
    ('lebara087.jar', jar_bytes, 0o644),
]

with zipfile.ZipFile(out_zip, 'w', zipfile.ZIP_DEFLATED) as z:
    for name, content, mode in files:
        zi = zipfile.ZipInfo(name, date_time=(2026, 12, 26, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_DEFLATED
        zi.external_attr = (0o100000 | mode) << 16
        z.writestr(zi, content)

sha = hashlib.sha256(open(out_zip, 'rb').read()).hexdigest()
print(f"Built {out_zip}")
print(f"Size: {os.path.getsize(out_zip)} bytes, SHA-256: {sha}")
print(f"lebara087.jar: {len(jar_bytes)} bytes, SHA-256: {hashlib.sha256(jar_bytes).hexdigest()}")
