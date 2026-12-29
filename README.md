# ZenXCloud IP Routing

Independent clean-room IP-routing control-plane starter for one gateway and multiple Linux VPS nodes.

**Release:** v0.3 preview — admin/reseller/customer management, authenticated WireGuard peer lifecycle, and opt-in nftables reconciliation are implemented. Packet forwarding remains disabled by default and has not been verified across real VPS providers. Do not expose production customer traffic or sell forwarding until end-to-end testing is complete.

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

## Current release status

The repository contains a customer portal at `/customer`, customer accounts with tenant-scoped node/rule access, a plan catalogue, and manual subscription/invoice records. These are billing foundations only: no payment provider or automatic payment verification is connected. Network forwarding remains a controlled preview and must be tested on real VPS infrastructure before production use.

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


## Forwarding and reseller dashboard preview

The dashboard now includes node creation/revocation, TCP/UDP forwarding rule creation/toggle/delete, reseller port-pool creation, reseller API-key sign-in, and audit viewing. The gateway repository also includes an opt-in nftables reconciler that maintains only the dedicated `inet zenxcloud` table. See [docs/AUTOMATIC-FORWARDING.md](docs/AUTOMATIC-FORWARDING.md).

The firewall reconciler is **disabled by default**. Configure `ZENXCLOUD_FIREWALL_ENABLED=true`, `ZENXCLOUD_PUBLIC_IP`, and `ZENXCLOUD_WAN_INTERFACE` in `/etc/zenxcloud-routing.env`, review the forwarding documentation, then enable `zenxcloud-firewall.timer`. The node must already have a working WireGuard peer and the service target must listen on the mapped port.

This is still a controlled preview: the node one-click bootstrap can optionally configure the node-side WireGuard tunnel when gateway endpoint, gateway public key, and unique node overlay address are provided. The gateway peer must be registered separately. Real multi-VPS forwarding, firewall coexistence, throughput, failure recovery, reseller isolation and security testing on your own VPS fleet are not yet verified. Do not sell or expose production traffic until those tests pass.


## Reseller console

The dedicated reseller dashboard is available at `/reseller`. Admins create reseller accounts and allocate non-overlapping port pools; each reseller signs in with its one-time API key, allocates nodes from its pool, creates forwarding rules within those allocations, and manages customers at `/manage-customers`. See [docs/RESELLER-GUIDE.md](docs/RESELLER-GUIDE.md). This is a control-plane dashboard; it does not by itself prove that public traffic is forwarding successfully.

## Customer portal

See [docs/CUSTOMER-PORTAL.md](docs/CUSTOMER-PORTAL.md). Admins and resellers can use `/manage-customers` to create customer accounts, assign nodes, and create plans. Customers sign in at `/customer` to view assigned nodes, manage allowed forwarding rules, and view subscription/invoice records. Payment collection is not connected.

## Multi-provider Transit IP management (preview branch)

The `feature/complete-admin-user-and-settings-panels` branch adds a dedicated admin Transit IP console at `/transit-admin` and a customer Transit IP page at `/customer/transit`.

- Add multiple upstream providers (ServerVerse Labs, generic HTTPS REST providers, and manual inventory).
- Store provider API credentials encrypted with Fernet using `ZENXCLOUD_SECRET`; credentials are never returned by the API.
- Import IPv4/IPv6 addresses, prefix lengths, gateways and provider notes into a central inventory.
- Assign and revoke IPs for active customer accounts; customers see only their own active assignments.
- Admin APIs: `GET/POST /api/admin/providers`, `POST /api/admin/providers/status`, `GET/POST /api/admin/transit-ips`, `POST /api/admin/transit-ips/assign`, `POST /api/admin/transit-ips/revoke`.
- Customer API: `GET /api/customer/transit-ips`.

Provider API keys and base URLs can be saved, but automatic provider synchronization/provisioning is intentionally adapter-gated. The ServerVerse IP-list and token endpoints must be implemented from its official API schema; the panel does not guess undocumented endpoints or claim live provider sync. Manual IP inventory and customer allocation are available now.

Preview one-click install from this branch (Ubuntu 22.04):

```bash
curl -fsSL https://raw.githubusercontent.com/sureshkumak26-art/ZenXCloud-IP-Routing/feature/complete-admin-user-and-settings-panels/scripts/one-click-gateway.sh | sudo bash
```

After installation, open `/transit-admin` through the configured HTTPS reverse proxy. Customer login is available at `/customer/transit`. Keep gateway port 7500 private and use HTTPS.


## Local VPS nodes and customer registration

- Create a node in the control panel and select **Local VPS** or **Remote VPS**. Set its public IP and region if known.
- Copy the one-time installer command and run it as root on the Ubuntu/Debian VPS. The node agent makes outbound HTTPS heartbeats; it does not expose SSH or execute remote shell commands.
- Heartbeats report hostname, public IP (when reachable), OS, CPU count, RAM, disk capacity and network byte counters. Nodes are shown online when a heartbeat was received within 90 seconds.
- Public customer registration is available at `/register`; customer sign-in is at `/customer`. Passwords are PBKDF2-hashed.
- Registration is enabled by default and administrator approval is enabled by default. Set `ZENXCLOUD_REGISTRATION_ENABLED=false` to close signups or `ZENXCLOUD_REGISTRATION_APPROVAL=false` for automatic account activation. Approve/reject pending signups in `/admin`.
- Use HTTPS for the panel before installing nodes. Node tokens are one-time display secrets; revoke and recreate a node if a token is exposed.
[exit status 0]