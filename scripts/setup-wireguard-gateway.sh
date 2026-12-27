#!/usr/bin/env bash
set -euo pipefail
# Ubuntu 22.04 gateway. Does not change firewall rules or enable IP forwarding.
if [[ $EUID -ne 0 ]]; then echo 'Run as root'; exit 1; fi
WG_IF="${ZENXCLOUD_WG_INTERFACE:-wg0}"; WG_PORT="${ZENXCLOUD_WG_PORT:-51820}"; WG_ADDR="${ZENXCLOUD_WG_ADDRESS:-10.77.0.1/16}"
[[ "$WG_IF" =~ ^[a-zA-Z0-9_-]{1,15}$ ]] || { echo 'Invalid interface name'; exit 1; }
[[ "$WG_PORT" =~ ^[0-9]+$ ]] && ((WG_PORT >= 1 && WG_PORT <= 65535)) || { echo 'Invalid UDP port'; exit 1; }
command -v apt-get >/dev/null || { echo 'Ubuntu/Debian apt is required'; exit 1; }
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y wireguard wireguard-tools
install -d -m 700 /etc/wireguard
if [[ -e "/etc/wireguard/${WG_IF}.conf" ]]; then echo "Refusing to overwrite /etc/wireguard/${WG_IF}.conf"; exit 1; fi
umask 077
wg genkey | tee "/etc/wireguard/${WG_IF}.key" | wg pubkey > "/etc/wireguard/${WG_IF}.pub"
PRIV=$(cat "/etc/wireguard/${WG_IF}.key")
cat > "/etc/wireguard/${WG_IF}.conf" <<CFG
[Interface]
Address = ${WG_ADDR}
ListenPort = ${WG_PORT}
PrivateKey = ${PRIV}
SaveConfig = false
CFG
chmod 600 "/etc/wireguard/${WG_IF}.conf" "/etc/wireguard/${WG_IF}.key"
systemctl enable "wg-quick@${WG_IF}"
systemctl start "wg-quick@${WG_IF}"
echo
printf 'Gateway WireGuard public key: '; cat "/etc/wireguard/${WG_IF}.pub"
echo "Gateway tunnel interface: ${WG_IF} (${WG_ADDR}), UDP ${WG_PORT}"
echo 'Allow this UDP port in your provider security group and existing host firewall if needed.'
echo 'No existing firewall rules were modified.'