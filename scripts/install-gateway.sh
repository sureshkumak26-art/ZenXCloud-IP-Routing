#!/usr/bin/env bash
set -Eeuo pipefail
[[ $EUID -eq 0 ]] || { echo 'Run as root'; exit 1; }
ROOT=/opt/zenxcloud-routing
command -v apt-get >/dev/null || { echo 'Ubuntu/Debian with apt required'; exit 1; }
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y python3 python3-venv curl ca-certificates wireguard-tools iproute2 iptables nftables openssl
install -d -m 0750 "$ROOT" /var/lib/zenxcloud-routing
cp -a . "$ROOT/"
python3 -m venv "$ROOT/venv"
"$ROOT/venv/bin/pip" install --upgrade pip
"$ROOT/venv/bin/pip" install -r "$ROOT/requirements.txt"
if [[ ! -f /etc/zenxcloud-routing.env ]]; then
  SECRET=$(openssl rand -hex 48)
  PASS=$(openssl rand -base64 24)
  PUBLIC_IP=$(curl -4fsS https://api.ipify.org || echo YOUR_GATEWAY_IPV4)
  cat > /etc/zenxcloud-routing.env <<EOF
ZENXCLOUD_HOST=127.0.0.1
ZENXCLOUD_PORT=7500
ZENXCLOUD_DB=/var/lib/zenxcloud-routing/state.sqlite3
ZENXCLOUD_ADMIN_USER=admin
ZENXCLOUD_ADMIN_PASSWORD=$PASS
ZENXCLOUD_SECRET=$SECRET
ZENXCLOUD_PUBLIC_IP=$PUBLIC_IP
ZENXCLOUD_PUBLIC_URL=https://YOUR_PANEL_DOMAIN
ZENXCLOUD_FIREWALL_ENABLED=false
ZENXCLOUD_WAN_INTERFACE=ens3
ZENXCLOUD_WG_INTERFACE=wg0
EOF
  chmod 600 /etc/zenxcloud-routing.env
  echo "Admin password created in /etc/zenxcloud-routing.env"
fi
install -m 0644 systemd/zenxcloud-gateway.service /etc/systemd/system/zenxcloud-gateway.service
install -m 0644 systemd/zenxcloud-firewall.service /etc/systemd/system/zenxcloud-firewall.service
install -m 0644 systemd/zenxcloud-firewall.timer /etc/systemd/system/zenxcloud-firewall.timer
systemctl daemon-reload
systemctl enable --now zenxcloud-gateway
if grep -qi '^ZENXCLOUD_FIREWALL_ENABLED=true$' /etc/zenxcloud-routing.env; then
  systemctl enable --now zenxcloud-firewall.timer
fi
printf '\nGateway API started on 127.0.0.1:7500. Put HTTPS reverse proxy in front.\n'
