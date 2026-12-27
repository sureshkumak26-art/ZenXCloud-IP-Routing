# Security checklist

- Run the control plane behind Caddy/Nginx with valid HTTPS.
- Keep 7500 bound to loopback; do not expose it on a public interface.
- Keep environment files mode 0600.
- Do not flush existing firewall rules during installation.
- Never enable broad 1-65535 forwarding by default.
- Allocate non-overlapping ranges and reserve management/tunnel ports.
- Keep an out-of-band VPS console open before changing SSH or firewall settings.
- Validate every route against the node's assigned range and reseller pool.
- Require explicit approval before applying kernel firewall changes.
- Back up the SQLite database before upgrades.
- Firewall reconciliation is opt-in and must be tested on a disposable VPS first.
- v0.1.0 did not configure a live packet-forwarding data plane; current forwarding remains a preview pending real fleet testing.
