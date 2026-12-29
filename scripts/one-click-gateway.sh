#!/usr/bin/env bash
set -Eeuo pipefail
# One-command gateway installer for Ubuntu 22.04.
[[ $EUID -eq 0 ]] || { echo "Run: curl ... | sudo bash"; exit 1; }
command -v apt-get >/dev/null || { echo "Ubuntu/Debian with apt is required"; exit 1; }
command -v curl >/dev/null || { apt-get update; apt-get install -y curl ca-certificates; }
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
ARCHIVE="https://api.github.com/repos/sureshkumak26-art/ZenXCloud-IP-Routing/tarball/feature/complete-admin-user-and-settings-panels"
curl -fL --retry 3 "$ARCHIVE" -o "$TMP/repo.tar.gz"
tar -xzf "$TMP/repo.tar.gz" -C "$TMP"
SRC=$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -n1)
[[ -n "$SRC" && -f "$SRC/scripts/install-gateway.sh" ]] || { echo "Repository archive did not contain installer"; exit 1; }
cd "$SRC"
bash scripts/install-gateway.sh
echo
echo "ZenXCloud gateway base installation completed."
echo "Credentials: sudo cat /etc/zenxcloud-routing.env"
echo "Dashboard backend: http://127.0.0.1:7500 (loopback only)"
echo "Configure HTTPS reverse proxy before remote access."
