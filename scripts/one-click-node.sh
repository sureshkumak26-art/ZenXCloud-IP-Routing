#!/usr/bin/env bash
set -Eeuo pipefail
# One-command node agent installer for Ubuntu 22.04.
[[ $EUID -eq 0 ]] || { echo "Run as root"; exit 1; }
: "${ZENXCLOUD_TOKEN:?Export ZENXCLOUD_TOKEN from the gateway-issued node token first}"
: "${ZENXCLOUD_CONTROL_URL:?Export ZENXCLOUD_CONTROL_URL as your HTTPS panel URL first}"
[[ "$ZENXCLOUD_CONTROL_URL" == https://* ]] || { echo "HTTPS control URL required"; exit 1; }
command -v apt-get >/dev/null || { echo "Ubuntu/Debian with apt is required"; exit 1; }
command -v curl >/dev/null || { apt-get update; apt-get install -y curl ca-certificates; }
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
curl -fL --retry 3 "https://api.github.com/repos/sureshkumak26-art/ZenXCloud-IP-Routing/tarball/main" -o "$TMP/repo.tar.gz"
tar -xzf "$TMP/repo.tar.gz" -C "$TMP"
SRC=$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -n1)
[[ -n "$SRC" && -f "$SRC/scripts/install-node.sh" ]] || { echo "Repository archive did not contain installer"; exit 1; }
cd "$SRC"
bash scripts/install-node.sh
if [[ -n "\${ZENXCLOUD_GATEWAY_ENDPOINT:-}" || -n "\${ZENXCLOUD_GATEWAY_PUBLIC_KEY:-}" || -n "\${ZENXCLOUD_NODE_ADDRESS:-}" ]]; then
  : "\${ZENXCLOUD_GATEWAY_ENDPOINT:?Set gateway public IPv4/DNS}"
  : "\${ZENXCLOUD_GATEWAY_PUBLIC_KEY:?Set gateway WireGuard public key}"
  : "\${ZENXCLOUD_NODE_ADDRESS:?Set unique overlay IP, e.g. 10.77.0.2/32}"
  bash scripts/setup-wireguard-node.sh
fi
