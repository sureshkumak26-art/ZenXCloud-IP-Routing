# Customer portal and billing foundations

## Customer access
- Admin or reseller creates a customer using `POST /api/customers`.
- The response includes a customer username and initial invoice ID. The password is set by the creator and should be shared securely out-of-band.
- Customers sign in at `/customer` using the existing username/password login.
- Admin/reseller assigns a registered node using `POST /api/customers/assign-node`.
- Customer sessions can see only nodes assigned to their customer account and can manage forwarding rules only on those nodes.

## Plans and subscriptions
- Public plan catalogue: `GET /api/plans`.
- Admin creates plans with `POST /api/plans`.
- Admin can record a subscription using `POST /api/customers/subscription`.
- Invoices and subscription records are manual foundations. No payment provider is connected and no payment is collected or verified by this release.

## Example API payloads
Create customer:
```json
{"username":"customer01","password":"use-a-unique-long-password","full_name":"Customer One","plan_id":"starter"}
```
Assign node:
```json
{"customer_id":"CUSTOMER_ID","node_id":"NODE_ID"}
```
Create plan:
```json
{"id":"business","name":"Business","price_minor":149900,"currency":"INR","port_limit":100,"bandwidth_gb":2000}
```

## Important
The portal is an account/management layer, not proof of working network forwarding. Enable firewall reconciliation only after WireGuard, routes, provider firewall, and actual TCP/UDP traffic are verified on real gateway and node VPS instances. Review backups, TLS, firewall policy, and secrets before production.
