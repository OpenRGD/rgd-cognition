#!/usr/bin/env bash
# Explicitly run a new diagnostic trial; preserve original stage and results.
set -euo pipefail
umask 077
ROOT="$(realpath -e "$1")"
PROFILE=N150_HOST
if [ "$#" -eq 2 ]; then PROFILE="$2"; fi
test "$ROOT" = "$1"
[[ "$ROOT" =~ ^/var/tmp/rgd-cog-native\.[A-Za-z0-9]+$ ]]
test "$(id -u)" -ne 0
test "$(stat -c '%u:%a' "$ROOT")" = "$(id -u):700"
case "$PROFILE" in
  N150_HOST)
    grep -E '^model name.*\bN150\b' /proc/cpuinfo >/dev/null
    echo "aea552cfa775da81b2ce9fad15c6a806b8c72744e6962544fc6e4ed1c751e49a  $ROOT/results/native-report.json" | sha256sum -c
    test -s "$ROOT/results/service.log"
    ;;
  UBUNTU22_CI_COMPAT) test "$GITHUB_ACTIONS" = true ;;
  *) exit 2 ;;
esac
CODE="$ROOT/diagnostic-code"
test "$(realpath -e "$(dirname "$0")/../..")" = "$CODE"
test "$(git -C "$ROOT/cog" rev-parse HEAD)" = 15aad68016c31a98a253271d9ecd1014d240d100
test -z "$(git -C "$CODE" status --porcelain --untracked-files=all)"
test -f "$ROOT/build-receipt.json"
test -x "$ROOT/build/bin/llama-server"
test "$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)" -ge 5242880
exec 9>"$ROOT/m31b2r.lock"
flock -n 9
for unit in rgd-cog-lab.service rgd-cog-soak-01d.service rgd-cog-native-bench.service; do
  load="$(systemctl show "$unit" -p LoadState --value)"
  if [ "$load" != not-found ]; then
    state="$(systemctl show "$unit" -p ActiveState --value)"
    test "$state" = inactive || { echo "UNIT_NOT_INACTIVE: $unit $state"; exit 2; }
  fi
done
OUT="$(mktemp -d "$ROOT/results-m31b2r.XXXXXX")"
UNIT=rgd-cog-native-bench.service
echo "M31B2R_NEW_RESULTS=$OUT"
# Same reviewed systemd caps, new write directory only. No original result writes.
rc=0
sudo systemd-run --unit="$UNIT" --wait --pipe --collect \
  -p "User=$(id -un)" -p "Group=$(id -gn)" \
  -p "WorkingDirectory=$ROOT" -p UMask=0077 \
  -p PrivateNetwork=yes -p PrivateDevices=yes \
  -p ProtectSystem=strict -p ProtectHome=yes \
  -p "ReadWritePaths=$OUT" \
  -p NoNewPrivileges=yes -p CapabilityBoundingSet= -p AmbientCapabilities= \
  -p 'RestrictAddressFamilies=AF_INET AF_INET6 AF_NETLINK' \
  -p ProtectKernelTunables=yes -p ProtectKernelModules=yes \
  -p ProtectControlGroups=yes -p RestrictSUIDSGID=yes -p RestrictNamespaces=yes \
  -p CPUQuota=200% -p CPUQuotaPeriodSec=100ms \
  -p MemoryHigh=3G -p MemoryMax=4G -p MemorySwapMax=0 \
  -p TasksMax=32 -p RuntimeMaxSec=900s -p TimeoutStopSec=10s \
  -p KillMode=control-group -p Restart=no \
  /usr/bin/env -i PATH=/usr/bin:/bin LANG=C.UTF-8 HOME="$ROOT" TMPDIR="$OUT" \
  "$ROOT/venv/bin/python" -B "$CODE/tools/provider_lab/diagnostic_native.py" compare \
    --stage "$ROOT" --out "$OUT" --profile "$PROFILE" --confirm-fixture-only \
  2>&1 | tee "$OUT/service.log" || rc=$?
echo "M31B2R_SERVICE_EXIT=$rc"
systemctl show "$UNIT" -p ActiveState -p MainPID
test "$(systemctl show "$UNIT" -p ActiveState --value)" = inactive
for file in historical-recovery.json events.jsonl diagnostic-report.json service.log; do
  if [ -f "$OUT/$file" ]; then sha256sum "$OUT/$file"; fi
done
if [ "$PROFILE" = N150_HOST ]; then
  echo "aea552cfa775da81b2ce9fad15c6a806b8c72744e6962544fc6e4ed1c751e49a  $ROOT/results/native-report.json" | sha256sum -c
fi
echo "M31B2R_RESULTS=$OUT"
exit "$rc"
