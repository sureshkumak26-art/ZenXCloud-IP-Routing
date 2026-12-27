# ZenXCloud IP Routing

Independent clean-room IP-routing control-plane starter for one gateway and multiple Linux VPS nodes.

**Release:** v0.1.0 — management/API foundation only. Real packet forwarding is not enabled in this release. Do not use for production traffic or sell forwarding services yet.

## Download source package

Download [ZenXCloud-IP-Routing-v0.1.0.zip](./ZenXCloud-IP-Routing-v0.1.0.zip), extract it, and follow the bundled README.

## Quick start

```bash
git clone https://github.com/sureshkumak26-art/ZenXCloud-IP-Routing.git
cd ZenXCloud-IP-Routing
unzip -o ZenXCloud-IP-Routing-v0.1.0.zip
cd zenxcloud-ip-routing
sudo bash scripts/install-gateway.sh
```

The gateway control plane binds to 127.0.0.1:7500. Put Caddy/Nginx with HTTPS in front; never expose port 7500 directly. Configure a node in the admin API, then install the node agent using the one-time token and HTTPS control URL.

## Included

- FastAPI control plane, SQLite persistence, admin authentication and audit log.
- Multi-node registration, heartbeat and revocation.
- Port-range validation, reserved-port protection and TCP/UDP rule metadata.
- Reseller and port-pool API foundation.
- Gateway/node systemd services and installation scripts.
- Dark ZenXCloud admin dashboard.

## Important limitations

The v0.1.0 node agent sends outbound HTTPS heartbeats only. It does not establish a WireGuard tunnel or configure nftables/iptables forwarding. Live traffic forwarding, SSH mapping, automatic listener forwarding, traffic graphs and full reseller UI are roadmap items. The dashboard/API are not a complete production hosting panel.

## Tests

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

## Security

Read [docs/SECURITY.md](https://github.com/sureshkumak26-art/ZenXCloud-IP-Routing/blob/main/zenxcloud-ip-routing/docs/SECURITY.md). Use HTTPS, keep secrets root-only, restrict port pools, and never flush existing firewall rules during installation.

License: MIT for this independent ZenXCloud starter package.
