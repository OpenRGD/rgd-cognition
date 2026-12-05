#!/usr/bin/env bash
# Unprivileged, finite staging only. No package manager, installation or daemon.
set -euo pipefail
umask 077
export GIT_TERMINAL_PROMPT=0 GIT_OPTIONAL_LOCKS=0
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
test "$(uname -m)" = x86_64
grep -qx 'ID=ubuntu' /etc/os-release
grep -qx 'VERSION_ID="22.04"' /etc/os-release
for cmd in git curl cmake gcc g++ make sha256sum timeout systemctl; do
  command -v "$cmd" >/dev/null || { echo "MISSING_TOOL: $cmd"; exit 2; }
done
CMAKE_BIN="$(realpath -e "$(command -v cmake)")"
test -f "$CMAKE_BIN" && test -x "$CMAKE_BIN"
echo "CMAKE_BIN=$CMAKE_BIN"
"$CMAKE_BIN" --version
/usr/bin/python3 -c 'import sys,venv; sys.exit(0 if sys.version_info[:2]==(3,10) else 1)'
test "$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)" -ge 5242880
test "$(df -Pk "$ROOT" | awk 'END{print $4}')" -ge 8388608
for unit in rgd-cog-lab.service rgd-cog-soak-01d.service rgd-cog-native-bench.service; do
  load="$(systemctl show "$unit" -p LoadState --value)"
  if [ "$load" != not-found ]; then
    state="$(systemctl show "$unit" -p ActiveState --value)"
    test "$state" = inactive || { echo "UNIT_NOT_INACTIVE: $unit $state"; exit 2; }
  fi
done
test -d "$ROOT/cog/.git"
test "$(git -C "$ROOT/cog" rev-parse HEAD:tools/provider_lab/run.py)" = a407404eb2649c09c33d2a6ce60021c320d5a1cf
test "$(git -C "$ROOT/cog" rev-parse HEAD:tools/provider_lab/model-lock.json)" = 19674d7609a22450d2354d43bab4951ec2e8aa15
test -z "$(git -C "$ROOT/cog" status --porcelain --untracked-files=all)"
for dir in core core-b llama models build venv results pkg; do
  test ! -e "$ROOT/$dir"
done
test ! -e "$ROOT/build-receipt.json"
mkdir "$ROOT/models" "$ROOT/results" "$ROOT/pkg"
echo "===== M31B2 STAGE / NO ROBOT SERVICES CHANGED ====="
echo "stage=$ROOT profile=$PROFILE"
clone_exact() {
  local name="$1" url="$2" commit="$3"
  git init -q "$ROOT/$name"
  git -C "$ROOT/$name" remote add origin "$url"
  git -C "$ROOT/$name" fetch -q --depth=1 origin "$commit"
  git -C "$ROOT/$name" -c core.hooksPath=/dev/null checkout -q --detach "$commit"
  test "$(git -C "$ROOT/$name" rev-parse HEAD)" = "$commit"
  test -z "$(git -C "$ROOT/$name" status --porcelain --untracked-files=all)"
}
clone_exact core https://github.com/OpenRGD/openrgd.git afe1a831b950a4e6560f0285a0103fc4eaa343b7
clone_exact core-b https://github.com/OpenRGD/openrgd.git 55a034ceb1cdaab8bed6848fcdde85c9436bc9e0
clone_exact llama https://github.com/ggml-org/llama.cpp.git be47fb9285779e900915bd8246eb9664110d4ba5
git -C "$ROOT/cog" fetch -q --no-tags --depth=1 origin df8e9d980bad437edf89c79e2c6c689ef82f1ec9
# Separate venv, reviewed exact dependency versions (not hash-locked).
/usr/bin/python3 -m venv "$ROOT/venv"
PY="$ROOT/venv/bin/python"
"$PY" -m pip --isolated --disable-pip-version-check install --no-cache-dir \
  -r "$ROOT/cog/requirements-ci.txt" -r "$ROOT/cog/requirements-rgd-ci.txt"
# Package builds operate on exact exported source copies, not the clean owner checkouts.
for repo in core cog; do
  mkdir "$ROOT/pkg/$repo"
  git -C "$ROOT/$repo" archive HEAD | tar -xf - -C "$ROOT/pkg/$repo"
done
"$PY" -m pip --isolated --disable-pip-version-check install --no-build-isolation \
  --no-deps --no-cache-dir "$ROOT/pkg/core" "$ROOT/pkg/cog"
"$PY" -m pip check
(
  cd "$ROOT/models"
  curl -fL --retry 2 --max-time 300 --max-filesize 2147483648 \
    -o qwen2.5-0.5b-instruct-q4_k_m.gguf \
    https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/6dd44a1fb35d11b5d1b28902876ce3cc9e882d0e/qwen2.5-0.5b-instruct-q4_k_m.gguf
  echo '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db  qwen2.5-0.5b-instruct-q4_k_m.gguf' | sha256sum -c
  curl -fL --retry 2 --max-time 300 --max-filesize 2147483648 \
    -o qwen2.5-1.5b-instruct-q4_k_m.gguf \
    https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/dd26da440ef0330c47919d1ecae0966d24022222/qwen2.5-1.5b-instruct-q4_k_m.gguf
  echo '6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e  qwen2.5-1.5b-instruct-q4_k_m.gguf' | sha256sum -c
)
echo "===== NATIVE CONFIGURE / CPU ONLY ====="
env -i HOME="$ROOT" PATH=/usr/bin:/bin LANG=C.UTF-8 CC=/usr/bin/gcc CXX=/usr/bin/g++ \
  nice -n 10 "$CMAKE_BIN" -S "$ROOT/llama" -B "$ROOT/build" \
  -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
  -DGGML_NATIVE=ON -DGGML_CPU=ON -DGGML_BACKEND_DL=OFF \
  -DGGML_CUDA=OFF -DGGML_VULKAN=OFF -DGGML_BLAS=OFF \
  -DGGML_OPENMP=ON -DGGML_CCACHE=OFF \
  -DLLAMA_CURL=OFF -DLLAMA_HTTPLIB=ON -DLLAMA_OPENSSL=OFF \
  -DLLAMA_BUILD_COMMON=ON -DLLAMA_BUILD_TOOLS=ON -DLLAMA_BUILD_SERVER=ON \
  -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF
env -i HOME="$ROOT" PATH=/usr/bin:/bin LANG=C.UTF-8 \
  timeout 35m nice -n 10 "$CMAKE_BIN" --build "$ROOT/build" --target llama-server --parallel 2
"$PY" -B "$ROOT/cog/tools/provider_lab/native_host.py" record \
  --stage "$ROOT" --profile "$PROFILE" --confirm-fixture-only
echo "NATIVE_STAGE_READY: $ROOT"
