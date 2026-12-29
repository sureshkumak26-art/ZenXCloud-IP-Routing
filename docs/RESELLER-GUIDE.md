# ZenXCloud reseller console

The reseller console is available at `/reseller` after the gateway is installed and the HTTPS reverse proxy is configured.

## Admin setup

1. Sign in to the main dashboard as the gateway administrator.
2. Open the reseller section and create a reseller with a non-overlapping public port pool, for example `40000-44999`.
3. Copy the generated reseller API key. It is displayed only once. Send it to the reseller through a secure channel.
4. Keep the gateway admin password and reseller API keys private.

## Reseller workflow

1. Open `https://YOUR_PANEL_DOMAIN/reseller`.
2. Sign in with the reseller API key.
3. Create node allocations. The gateway allocates a contiguous block from the reseller's pool and rejects overlaps.
4. Copy the one-time node token and install the node using `scripts/one-click-node.sh` and the HTTPS control-plane URL.
5. Open `/manage-customers` to create customer accounts and assign an allocated node.
6. Add forwarding rules from the reseller console. Rules are checked against the node's allocated public port range.
7. Customers use `/customer` to view their assigned nodes and manage permitted rules.

## Important limitations

The console manages control-plane records. A saved forwarding rule is not proof that packets are being forwarded. Live traffic requires a correctly configured WireGuard tunnel, gateway peer, node route, firewall reconciler and listening service. The reconciler is opt-in and disabled by default. Verify TCP and UDP from an external network before enabling customer traffic.

The current billing foundation creates plans and invoice records but does not collect money or verify UPI/crypto payments. Do not mark an invoice paid based only on a customer screenshot. Connect and verify a payment provider before automating paid subscriptions.

Reseller API keys are bearer credentials. Anyone who obtains a key can access that reseller's resources. Rotate/revoke keys if exposed; do not put them in public repositories, screenshots, URLs, or browser source code.
