#!/usr/bin/env bash
# Explicit setup only. Downloads public model assets; no profile or credentials.
set -euo pipefail
umask 077
test "$#" -eq 1
mkdir -m 700 -- "$1"
cd -- "$1"
BASE=https://huggingface.co/intfloat/multilingual-e5-small/resolve/8d923955b027282ba975c0a4c825486c9ca4c490/onnx
curl -q --fail --location --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time 300 --output model.onnx "$BASE/model.onnx"
curl -q --fail --location --proto '=https' --proto-redir '=https' --connect-timeout 15 --max-time 120 --output tokenizer.json "$BASE/tokenizer.json"
sha256sum -c <<'EOF'
ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665  model.onnx
0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39  tokenizer.json
EOF
