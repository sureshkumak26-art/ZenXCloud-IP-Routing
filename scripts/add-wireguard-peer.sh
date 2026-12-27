#!/usr/bin/env bash
set -euo pipefail
# Run on gateway. Adds one authenticated node peer; does not modify firewall rules.
if [[ $EUID -ne 0 ]]; then echo 'Run as root'; exit 1; fi
WG_IF="${ZENXCLOUD_WG_INTERFACE:-wg0}"; PUB="${1:-}"; ADDR="${2:-}"
[[ "$PUB" =~ ^[A-Za-z0-9+/]{43}=$ ]] || { echo 'Usage: sudo bash scripts/add-wireguard-peer.sh NODE_PUBLIC_KEY 10.77.x.y/32'; exit 2; }
python3 - "$ADDR" <<'PY'
import ipaddress,sys
try:
 n=ipaddress.ip_interface(sys.argv[1])
 assert n.version==4 and n.network.prefixlen==32 and n.ip in ipaddress.ip_network('10.77.0.0/16') and n.ip != ipaddress.ip_address('10.77.0.1')
except Exception: raise SystemExit('Node address must be a host /32 inside 10.77.0.0/16')
PY
CONF="/etc/wireguard/${WG_IF}.conf"
[[ -f "$CONF" ]] || { echo "Missing $CONF; run gateway setup first"; exit 1; }
if grep -qF "$PUB" "$CONF"; then echo 'Peer already exists in config'; exit 1; fi
cat >> "$CONF" <<CFG

[Peer]
PublicKey = ${PUB}
AllowedIPs = ${ADDR}
CFG
chmod 600 "$CONF"
wg set "$WG_IF" peer "$PUB" allowed-ips "$ADDR"
echo "Peer added: ${ADDR}. Persisted in ${CONF}."