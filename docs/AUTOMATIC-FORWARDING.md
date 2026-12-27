# Automatic firewall reconciliation (controlled preview)

ZenXCloud can reconcile active database rules into a **dedicated** `inet zenxcloud` nftables table. It does not flush UFW, iptables, nftables globally, or alter SSH rules. The reconciler validates database addresses/ports, performs `nft -c` first, and then applies a single nft batch.

## Preconditions
- Ubuntu 22.04 gateway with nftables installed.
- A working WireGuard gateway interface (default `wg0`) and node peers.
- Node overlay IPs reachable through that interface.
- Know the gateway public IPv4 and WAN interface (e.g. `eth0` or `ens3`).
- Confirm your provider security group and host firewall allow the intended inbound ports.
- Understand that the node must route replies to the gateway tunnel; this implementation SNATs matching flows to the gateway's WireGuard address.

## Configure (not enabled by default)
Add these settings to `/etc/zenxcloud-routing.env` after reviewing the impact:

```ini
ZENXCLOUD_FIREWALL_ENABLED=true
ZENXCLOUD_PUBLIC_IP=YOUR_GATEWAY_IPV4
ZENXCLOUD_WAN_INTERFACE=ens3
ZENXCLOUD_WG_INTERFACE=wg0
ZENXCLOUD_DB=/var/lib/zenxcloud-routing/state.sqlite3
```

Enable IPv4 forwarding only after confirming your existing host policy:
```bash
sudo sysctl -w net.ipv4.ip_forward=1
```
Persist it in a dedicated file if desired:
```bash
echo 'net.ipv4.ip_forward=1' | sudo tee /etc/sysctl.d/90-zenxcloud-routing.conf
sudo sysctl --system
```

Install and enable the timer:
```bash
sudo install -m 0755 scripts/reconcile-firewall.py /opt/zenxcloud-routing/scripts/reconcile-firewall.py
sudo install -m 0644 systemd/zenxcloud-firewall.service /etc/systemd/system/
sudo install -m 0644 systemd/zenxcloud-firewall.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now zenxcloud-firewall.timer
sudo systemctl start zenxcloud-firewall.service
sudo journalctl -u zenxcloud-firewall.service -n 100 --no-pager
```

## Rollback
Disable timer first:
```bash
sudo systemctl disable --now zenxcloud-firewall.timer
```
Remove only the ZenXCloud table:
```bash
sudo nft delete table inet zenxcloud
```
This leaves all other nftables tables untouched. Disable forwarding only if no other service relies on it.

**Limitations:** This preview reconciles IPv4 port forwarding to the node overlay address. It is not a complete production firewall policy, does not configure provider firewalls, does not configure node-local service binding, and has not been tested on your actual gateway/nodes. Validate in a disposable test VPS first.
