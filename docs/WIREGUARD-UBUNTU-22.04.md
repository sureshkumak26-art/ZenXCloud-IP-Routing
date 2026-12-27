# WireGuard overlay on Ubuntu 22.04 (v0.2 preview)

This provisions a WireGuard overlay. After the gateway interface is running, a node can register its public key with the control plane using its one-time node token; the gateway adds and persists the peer against that node's assigned overlay IP. This does **not** by itself configure customer port forwarding. Do not advertise this as a finished IP-routing service yet.

## Topology
- Gateway: `10.77.0.1/16`
- Each node: a unique host address in `10.77.0.0/16`, e.g. `10.77.0.2/32`
- Gateway UDP listen port: `51820` by default
- Node initiates the connection and uses `PersistentKeepalive = 25`, useful behind NAT.

## Gateway
From the repository root on the Ubuntu 22.04 gateway:
```bash
sudo bash scripts/setup-wireguard-gateway.sh
```
Copy the displayed gateway public key. Allow UDP 51820 in the VPS provider security group and in your existing host firewall if required. The script deliberately does not edit UFW, iptables, nftables, SSH, or IP forwarding.

## Node
On each Ubuntu 22.04 node, run from the repository root. Use the gateway public IP/DNS, gateway public key, and a unique node address:
```bash
sudo env \
  ZENXCLOUD_TOKEN='ONE_TIME_NODE_TOKEN' \
  ZENXCLOUD_CONTROL_URL='https://YOUR_PANEL_DOMAIN' \
  ZENXCLOUD_GATEWAY_ENDPOINT='GATEWAY_PUBLIC_IP' \
  ZENXCLOUD_GATEWAY_PUBLIC_KEY='GATEWAY_PUBLIC_KEY' \
  ZENXCLOUD_NODE_ADDRESS='10.77.0.2/32' \
  bash scripts/setup-wireguard-node.sh
```
The node script posts its public key over HTTPS using its node token. The control plane validates the key, associates it with that node's allocated overlay IP, adds the peer to the running gateway interface, and persists it using `wg-quick save`. No manual `wg set` step is needed. Repeat with a different overlay address and unique node token for every node. Verify on both machines with `sudo wg show`; on the node, `ping -c 3 10.77.0.1` should work if ICMP is permitted by the existing firewall.

## Safety and rollback
- Scripts refuse to overwrite an existing `wg0.conf` and do not flush or rewrite firewall rules.
- Keep SSH and your control panel reachable through their existing network path.
- Do not enable `net.ipv4.ip_forward` or add DNAT rules until you have a separate firewall policy and rollback plan.
- Stop the tunnel: `sudo systemctl disable --now wg-quick@wg0`.
- To remove only this interface after confirming it is the correct one: stop the service, then back up and remove `/etc/wireguard/wg0.conf`, `wg0.key`, and `wg0.pub`.

This is automated peer registration, but it is not a production-ready multi-tenant forwarding data plane. Test peer revocation/replacement, reboot persistence, routing, firewall coexistence, and real TCP/UDP traffic before exposing customer services.