# ZenXCloud IP Routing

Independent clean-room IP-routing control-plane starter for one gateway and multiple Linux VPS nodes.

**Release:** v0.1.0 — management/API foundation only. Real packet forwarding is not enabled in this release. Do not use for production traffic or sell forwarding services yet.

## Quick start

```bash
git clone https://github.com/sureshkumak26-art/ZenXCloud-IP-Routing.git
cd ZenXCloud-IP-Routing
sudo bash scripts/install-gateway.sh
```

The gateway control plane binds to 127.0.0.1:7500. Put Caddy/Nginx with HTTPS in front; never expose port 7500 directly. The installer creates a random admin password in `/etc/zenxcloud-routing.env`.

## Register nodes

Create a node through the authenticated API. The response contains a one-time node token. Copy this repository to the node VPS and run:

```bash
sudo env ZENXCLOUD_TOKEN='ONE_TIME_NODE_TOKEN' ZENXCLOUD_CONTROL_URL='https://routing.example.com' bash scripts/install-node.sh
```

The node agent only sends outbound HTTPS heartbeats in v0.1.0; it does not establish a tunnel or configure packet forwarding.


## Create your first node

After the HTTPS reverse proxy is configured, sign in to obtain an admin API token:

```bash
curl -fsS https://routing.example.com/api/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"YOUR_ADMIN_PASSWORD"}'
```

Use the returned token to register a node and allocate a non-overlapping port range:

```bash
curl -fsS https://routing.example.com/api/nodes \
  -H "Authorization: Bearer YOUR_ADMIN_API_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"name":"Node 01","assigned_ports":"40000-40099"}'
```

The response contains a one-time `node_token`. Keep it private. On the node VPS, clone this repository and run `scripts/install-node.sh` with that token and your HTTPS panel URL.

## Included

- FastAPI control plane, SQLite persistence, admin authentication and audit log.
- Multi-node registration, heartbeat and revocation.
- Port-range validation, reserved-port protection and TCP/UDP rule metadata.
- Reseller and port-pool API foundation.
- Gateway/node systemd services and installation scripts.
- Dark ZenXCloud admin dashboard.

## Important limitations

The live data plane is not implemented in v0.1.0. WireGuard peer provisioning, nftables/iptables forwarding, SSH mapping, automatic listener forwarding, traffic graphs, diagnostics and the full reseller/customer UI remain roadmap items. This is not a production routing panel yet.

## Tests

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

## Security

Read [docs/SECURITY.md](docs/SECURITY.md). Use HTTPS, keep secrets root-only, restrict port pools, and never flush existing firewall rules during installation. Keep gateway port 7500 bound to loopback.

License: MIT for this independent ZenXCloud starter package.


## v0.2 preview: WireGuard overlay (Ubuntu 22.04)

The repository includes manual WireGuard gateway/node provisioning scripts for an encrypted overlay between the gateway and Linux VPS nodes. Start with [docs/WIREGUARD-UBUNTU-22.04.md](docs/WIREGUARD-UBUNTU-22.04.md). This preview does not yet implement automatic peer lifecycle, customer TCP/UDP DNAT forwarding, firewall reconciliation, or production traffic accounting. The scripts do not modify existing firewall rules or enable IP forwarding.


## One-click Ubuntu 22.04 installers

Gateway (run on the gateway VPS):

```bash
curl -fsSL https://raw.githubusercontent.com/sureshkumak26-art/ZenXCloud-IP-Routing/main/scripts/one-click-gateway.sh | sudo bash
```

Node (replace both values with the one-time node token and your HTTPS panel URL):

```bash
sudo env ZENXCLOUD_TOKEN='ONE_TIME_NODE_TOKEN' ZENXCLOUD_CONTROL_URL='https://YOUR_PANEL_DOMAIN' bash -c 'curl -fsSL https://raw.githubusercontent.com/sureshkumak26-art/ZenXCloud-IP-Routing/main/scripts/one-click-node.sh | bash'
```

See [docs/ONE-CLICK-INSTALL.md](docs/ONE-CLICK-INSTALL.md). These bootstrap scripts install the current main branch. Review scripts before production use. The node installer currently installs the heartbeat service; WireGuard provisioning is a separate step. Neither installer enables customer traffic forwarding.
