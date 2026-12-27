# WireGuard overlay on Ubuntu 22.04 (v0.2 preview)

This adds a manually provisioned WireGuard overlay. It creates an encrypted gateway-to-node link, but does **not** automatically publish customer ports or configure packet forwarding. Do not advertise this as a finished IP-routing service yet.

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
  ZENXCLOUD_GATEWAY_ENDPOINT='GATEWAY_PUBLIC_IP' \
  ZENXCLOUD_GATEWAY_PUBLIC_KEY='GATEWAY_PUBLIC_KEY' \
  ZENXCLOUD_NODE_ADDRESS='10.77.0.2/32' \
  bash scripts/setup-wireguard-node.sh
```
The node script prints its public key. On the gateway, add it and the same node address:
```bash
sudo bash scripts/add-wireguard-peer.sh 'NODE_PUBLIC_KEY' '10.77.0.2/32'
```
Repeat with a different overlay address for every node. Do not reuse addresses or keys. Verify on both machines with `sudo wg show`; on the node, `ping -c 3 10.77.0.1` should work if ICMP is permitted by the existing firewall.

## Safety and rollback
- Scripts refuse to overwrite an existing `wg0.conf` and do not flush or rewrite firewall rules.
- Keep SSH and your control panel reachable through their existing network path.
- Do not enable `net.ipv4.ip_forward` or add DNAT rules until you have a separate firewall policy and rollback plan.
- Stop the tunnel: `sudo systemctl disable --now wg-quick@wg0`.
- To remove only this interface after confirming it is the correct one: stop the service, then back up and remove `/etc/wireguard/wg0.conf`, `wg0.key`, and `wg0.pub`.

This is a preview provisioning workflow, not a production-ready multi-tenant forwarding data plane. Automated peer lifecycle, rule reconciliation, port forwarding, traffic accounting, and reseller UI remain unfinished.