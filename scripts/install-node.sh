#!/usr/bin/env bash
set -Eeuo pipefail
[[ $EUID -eq 0 ]] || { echo 'Run as root'; exit 1; }
: "${ZENXCLOUD_TOKEN:?Set ZENXCLOUD_TOKEN from the panel-issued node token}"
: "${ZENXCLOUD_CONTROL_URL:?Set ZENXCLOUD_CONTROL_URL to your HTTPS panel URL}"
[[ "$ZENXCLOUD_CONTROL_URL" == https://* ]] || { echo 'HTTPS control URL required'; exit 1; }
apt-get update
apt-get install -y python3 python3-venv ca-certificates curl wireguard-tools iproute2 iptables
install -d -m 0750 /opt/zenxcloud-node /etc/zenxcloud-routing
cp agent/node_agent.py /opt/zenxcloud-node/node_agent.py
cat > /etc/zenxcloud-routing/node.env <<EOF
ZENXCLOUD_TOKEN=$ZENXCLOUD_TOKEN
ZENXCLOUD_CONTROL_URL=$ZENXCLOUD_CONTROL_URL
ZENXCLOUD_INTERVAL=15
EOF
chmod 600 /etc/zenxcloud-routing/node.env
install -m 0644 systemd/zenxcloud-node.service /etc/systemd/system/zenxcloud-node.service
systemctl daemon-reload
systemctl enable --now zenxcloud-node
printf 'Node agent installed. It makes outbound HTTPS heartbeats only.\n'
