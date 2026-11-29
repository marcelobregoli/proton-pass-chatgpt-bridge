#!/usr/bin/env bash
set -euo pipefail

SERVICE="proton-pass-chatgpt-bridge"
ACCOUNT="agent"

if ! command -v secret-tool >/dev/null 2>&1; then
  echo "secret-tool is required; no token was stored." >&2
  exit 1
fi

printf "Paste the Proton Pass AI-agent token (input hidden): "
IFS= read -r -s token
printf "\n"
token="${token#PROTON_PASS_PERSONAL_ACCESS_TOKEN=}"
token="$(printf '%s' "$token" | tr -d '\r\n')"

if [[ ! "$token" =~ ^pst_[^[:space:]]+::[^[:space:]]+$ ]]; then
  unset token
  echo "Token format not recognized. Nothing was stored." >&2
  exit 1
fi

if ! printf '%s' "$token" | secret-tool store \
    --label="Proton Pass ChatGPT Bridge" \
    service "$SERVICE" account "$ACCOUNT" >/dev/null; then
  unset token
  echo "Could not store token in the system keyring." >&2
  exit 1
fi

unset token
echo "AI-agent token stored in the system keyring. It was not printed or written to a file."
echo "Next: run proton-pass-bridge status to verify the scoped session."
