# Multi-provider Transit IP management

## Admin workflow
1. Sign in to the main admin panel and open **Transit IP admin** at `/transit-admin`.
2. Add each upstream provider. Supported records are ServerVerse Labs, generic HTTPS REST, and manual inventory.
3. Import IPv4 or IPv6 addresses with their prefix and optional gateway.
4. Find the customer's record ID in the customer manager and assign an available IP.
5. Revoke an assignment to return the address to the available pool.

## Customer workflow
Customers sign in at `/customer/transit` using their normal panel account. The API only returns active IP assignments associated with that customer.

## Credential handling
Provider API credentials are encrypted using Fernet and a key derived from `ZENXCLOUD_SECRET`. Set a strong random secret (at least 32 characters) and preserve it across restarts and backups. Changing it makes previously stored provider credentials unreadable.

## Provider adapter status
The panel stores provider name, type, HTTPS API base URL and encrypted credential. Automatic synchronization is not enabled by this preview. ServerVerse IP-listing, allocation and customer-token endpoints require its official API schema and verified request/response examples. Generic REST providers also require a provider-specific adapter before live calls are enabled. No fake IP availability or successful provisioning is reported.

## API summary
- `GET /api/admin/providers` — list providers without exposing credentials.
- `POST /api/admin/providers` — create provider.
- `POST /api/admin/providers/status` — enable or disable provider.
- `GET /api/admin/transit-ips` — list inventory and assignment state.
- `POST /api/admin/transit-ips` — import IP.
- `POST /api/admin/transit-ips/assign` — assign to an active customer.
- `POST /api/admin/transit-ips/revoke` — revoke assignment.
- `GET /api/customer/transit-ips` — customer-scoped IP list.

All admin endpoints require an admin bearer token. Customer IP listing requires a customer bearer token.
