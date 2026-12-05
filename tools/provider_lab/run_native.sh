#!/usr/bin/env bash
# Run only a staged, finite synthetic benchmark, not an installed service.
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
  N150_HOST) grep -E '^model name.*\bN150\b' /proc/cpuinfo >/dev/null ;;
  UBUNTU22_CI_COMPAT) test "$GITHUB_ACTIONS" = true ;;
  *) exit 2 ;;
esac
test -f "$ROOT/build-receipt.json"
test -x "$ROOT/build/bin/llama-server"
test ! -e "$ROOT/results/native-report.json"
test ! -e "$ROOT/results/service.log"
test "$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)" -ge 5242880
for unit in rgd-cog-lab.service rgd-cog-soak-01d.service rgd-cog-native-bench.service; do
  load="$(systemctl show "$unit" -p LoadState --value)"
  if [ "$load" != not-found ]; then
    state="$(systemctl show "$unit" -p ActiveState --value)"
    test "$state" = inactive || { echo "UNIT_NOT_INACTIVE: $unit $state"; exit 2; }
  fi
done
UNIT=rgd-cog-native-bench.service
echo "===== ISOLATED NATIVE BENCHMARK ====="
# Distinct transient cgroup; read-only stage except report directory.
# No systemd persistent file, service enable, external endpoint or COG socket.
# User supplementary groups may exist; not a full hostile-code sandbox.
sudo systemd-run --unit="$UNIT" --wait --pipe --collect \
  -p "User=$(id -un)" -p "Group=$(id -gn)" \
  -p "WorkingDirectory=$ROOT" -p UMask=0077 \
  -p PrivateNetwork=yes -p PrivateDevices=yes \
  -p ProtectSystem=strict -p ProtectHome=yes \
  -p "ReadWritePaths=$ROOT/results" \
  -p NoNewPrivileges=yes -p CapabilityBoundingSet= -p AmbientCapabilities= \
  -p 'RestrictAddressFamilies=AF_INET AF_INET6 AF_NETLINK' \
  -p ProtectKernelTunables=yes -p ProtectKernelModules=yes \
  -p ProtectControlGroups=yes -p RestrictSUIDSGID=yes -p RestrictNamespaces=yes \
  -p CPUQuota=200% -p CPUQuotaPeriodSec=100ms \
  -p MemoryHigh=3G -p MemoryMax=4G -p MemorySwapMax=0 \
  -p TasksMax=32 -p RuntimeMaxSec=900s -p TimeoutStopSec=10s \
  -p KillMode=control-group -p Restart=no \
  /usr/bin/env -i PATH=/usr/bin:/bin LANG=C.UTF-8 HOME="$ROOT" TMPDIR="$ROOT/results" \
  "$ROOT/venv/bin/python" -B "$ROOT/cog/tools/provider_lab/native_host.py" compare \
    --stage "$ROOT" --profile "$PROFILE" --confirm-fixture-only \
  2>&1 | tee "$ROOT/results/service.log"
test "$(systemctl show "$UNIT" -p ActiveState --value)" = inactive
test -f "$ROOT/results/native-report.json"
"$ROOT/venv/bin/python" -B -c 'import json,sys; p=json.load(open(sys.argv[1])); sys.exit(0 if p["execution_pass"] is True else 1)' "$ROOT/results/native-report.json"
sha256sum "$ROOT/results/native-report.json" "$ROOT/results/service.log"
echo "M31B2_NATIVE_REPORT_READY: $ROOT/results"
