# One-click install

These bootstrap commands install the current `main` branch. Review scripts before production use.

## Gateway (Ubuntu 22.04)

```bash
curl -fsSL https://raw.githubusercontent.com/sureshkumak26-art/ZenXCloud-IP-Routing/main/scripts/one-click-gateway.sh | sudo bash
```

Read the generated credentials locally:

```bash
sudo cat /etc/zenxcloud-routing.env
```

The API binds to loopback port 7500. Configure a TLS reverse proxy and DNS before exposing the panel.

## Node (Ubuntu 22.04)

Create a node in the admin API to receive its one-time node token. Then run on the node:

```bash
sudo env \
  ZENXCLOUD_TOKEN='PASTE_ONE_TIME_NODE_TOKEN' \
  ZENXCLOUD_CONTROL_URL='https://YOUR_PANEL_DOMAIN' \
  bash -c 'curl -fsSL https://raw.githubusercontent.com/sureshkumak26-art/ZenXCloud-IP-Routing/main/scripts/one-click-node.sh | bash'
```

This installs the heartbeat service. To also configure the node-side WireGuard interface in the same run, additionally export `ZENXCLOUD_GATEWAY_ENDPOINT`, `ZENXCLOUD_GATEWAY_PUBLIC_KEY`, and `ZENXCLOUD_NODE_ADDRESS` before running the command. The gateway peer still needs to be registered with `scripts/add-wireguard-peer.sh`. Node token and private WireGuard key are secrets; never publish them or commit them.

## Scope warning

One-click install does not mean production forwarding is complete. Current release is a control-plane + heartbeat foundation and manual WireGuard overlay preview. Customer packet forwarding, firewall reconciliation, live traffic accounting, automatic tunnel provisioning, hardened TLS/reverse-proxy deployment, and production multi-tenant verification remain unfinished.
