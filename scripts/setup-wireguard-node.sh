#!/usr/bin/env bash
set -euo pipefail
# Ubuntu 22.04 node. Does not enable forwarding, NAT, or change the node firewall.
if [[ $EUID -ne 0 ]]; then echo 'Run as root'; exit 1; fi
ENDPOINT="${ZENXCLOUD_GATEWAY_ENDPOINT:-}"; GATEWAY_PUB="${ZENXCLOUD_GATEWAY_PUBLIC_KEY:-}"; NODE_ADDR="${ZENXCLOUD_NODE_ADDRESS:-}"
WG_IF="${ZENXCLOUD_WG_INTERFACE:-wg0}"; WG_PORT="${ZENXCLOUD_WG_PORT:-51820}"
[[ "$ENDPOINT" =~ ^[A-Za-z0-9.-]+$ ]] || { echo 'Set ZENXCLOUD_GATEWAY_ENDPOINT to gateway public IPv4/DNS (no scheme or port)'; exit 2; }
[[ "$GATEWAY_PUB" =~ ^[A-Za-z0-9+/]{43}=$ ]] || { echo 'Set ZENXCLOUD_GATEWAY_PUBLIC_KEY from gateway setup output'; exit 2; }
python3 - "$NODE_ADDR" <<'PY'
import ipaddress,sys
try:
 n=ipaddress.ip_interface(sys.argv[1])
 assert n.version==4 and n.network.prefixlen==32 and n.ip in ipaddress.ip_network('10.77.0.0/16') and n.ip != ipaddress.ip_address('10.77.0.1')
except Exception: raise SystemExit('ZENXCLOUD_NODE_ADDRESS must be a host /32 inside 10.77.0.0/16')
PY
command -v apt-get >/dev/null || { echo 'Ubuntu/Debian apt is required'; exit 1; }
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y wireguard wireguard-tools
install -d -m 700 /etc/wireguard
[[ ! -e "/etc/wireguard/${WG_IF}.conf" ]] || { echo "Refusing to overwrite /etc/wireguard/${WG_IF}.conf"; exit 1; }
umask 077
wg genkey | tee "/etc/wireguard/${WG_IF}.key" | wg pubkey > "/etc/wireguard/${WG_IF}.pub"
PRIV=$(cat "/etc/wireguard/${WG_IF}.key")
cat > "/etc/wireguard/${WG_IF}.conf" <<CFG
[Interface]
Address = ${NODE_ADDR}
PrivateKey = ${PRIV}

[Peer]
PublicKey = ${GATEWAY_PUB}
Endpoint = ${ENDPOINT}:${WG_PORT}
AllowedIPs = 10.77.0.1/32
PersistentKeepalive = 25
CFG
chmod 600 "/etc/wireguard/${WG_IF}.conf" "/etc/wireguard/${WG_IF}.key"
systemctl enable "wg-quick@${WG_IF}"
systemctl start "wg-quick@${WG_IF}"
echo
printf 'Node WireGuard public key (add this on gateway): '; cat "/etc/wireguard/${WG_IF}.pub"
echo "Node tunnel address: ${NODE_ADDR}"
echo 'After adding this public key on the gateway, verify with: sudo wg show'