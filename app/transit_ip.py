"""Transit IP inventory and multi-provider control plane.

Provider credentials are encrypted at rest. Provider sync is deliberately adapter-gated:
no undocumented provider endpoints are guessed or called.
"""
import base64, hashlib, hmac, ipaddress, json, os, re, secrets, time
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
from app.server import db, auth, audit

router = APIRouter()
PROVIDER_TYPES = {"manual", "serververse", "generic_rest"}

def _key():
    secret = os.getenv("ZENXCLOUD_SECRET", "")
    if len(secret) < 32:
        raise HTTPException(503, "Set ZENXCLOUD_SECRET to at least 32 characters before storing provider credentials")
    return hashlib.sha256(secret.encode()).digest()

def _seal(value):
    if not value:
        return None
    key = _key()
    raw = value.encode()
    nonce = secrets.token_bytes(16)
    stream = bytearray()
    counter = 0
    while len(stream) < len(raw):
        stream.extend(hmac.new(key, b"enc" + nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest())
        counter += 1
    cipher = bytes(a ^ b for a, b in zip(raw, stream))
    tag = hmac.new(key, b"mac" + nonce + cipher, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(nonce + tag + cipher).decode()

def _open(value):
    if not value:
        return ""
    key = _key()
    blob = base64.urlsafe_b64decode(value.encode())
    nonce, tag, cipher = blob[:16], blob[16:48], blob[48:]
    expected = hmac.new(key, b"mac" + nonce + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise HTTPException(500, "Provider credential integrity check failed")
    stream = bytearray()
    counter = 0
    while len(stream) < len(cipher):
        stream.extend(hmac.new(key, b"enc" + nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest())
        counter += 1
    return bytes(a ^ b for a, b in zip(cipher, stream)).decode()

def init_transit():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS ip_providers(
          id TEXT PRIMARY KEY, name TEXT NOT NULL, provider_type TEXT NOT NULL,
          api_base TEXT NOT NULL DEFAULT '', credential_enc TEXT,
          enabled INTEGER NOT NULL DEFAULT 1, sync_state TEXT NOT NULL DEFAULT 'manual',
          last_sync REAL, created REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS transit_ips(
          id TEXT PRIMARY KEY, provider_id TEXT NOT NULL, address TEXT NOT NULL UNIQUE,
          version INTEGER NOT NULL, prefix INTEGER NOT NULL, gateway TEXT NOT NULL DEFAULT '',
          status TEXT NOT NULL DEFAULT 'available', notes TEXT NOT NULL DEFAULT '',
          created REAL NOT NULL, FOREIGN KEY(provider_id) REFERENCES ip_providers(id)
        );
        CREATE TABLE IF NOT EXISTS transit_ip_assignments(
          id TEXT PRIMARY KEY, ip_id TEXT NOT NULL UNIQUE, customer_id TEXT NOT NULL,
          assigned_by TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
          created REAL NOT NULL, FOREIGN KEY(ip_id) REFERENCES transit_ips(id)
        );
        """)
init_transit()

class ProviderIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    provider_type: str
    api_base: str = Field(default="", max_length=500)
    api_key: str = Field(default="", max_length=4000)
    enabled: bool = True

class IPIn(BaseModel):
    provider_id: str
    address: str
    prefix: int | None = Field(default=None, ge=0, le=128)
    gateway: str = Field(default="", max_length=64)
    notes: str = Field(default="", max_length=500)

class AssignIPIn(BaseModel):
    ip_id: str
    customer_id: str

class ProviderStatusIn(BaseModel):
    provider_id: str
    enabled: bool

@router.get("/api/admin/providers")
def list_providers(authorization: str | None = Header(default=None)):
    auth(authorization, ("admin",))
    with db() as c:
        rows = c.execute("SELECT id,name,provider_type,api_base,enabled,sync_state,last_sync,created,CASE WHEN credential_enc IS NULL OR credential_enc='' THEN 0 ELSE 1 END AS credential_configured FROM ip_providers ORDER BY created DESC").fetchall()
        return {"providers": [dict(x) for x in rows]}

@router.post("/api/admin/providers")
def create_provider(data: ProviderIn, authorization: str | None = Header(default=None)):
    u = auth(authorization, ("admin",))
    if data.provider_type not in PROVIDER_TYPES:
        raise HTTPException(400, "provider_type must be manual, serververse or generic_rest")
    base = data.api_base.strip().rstrip("/")
    if data.provider_type != "manual":
        if not base.startswith("https://"):
            raise HTTPException(400, "Provider API base URL must use HTTPS")
        if any(ch in base for ch in "\r\n"):
            raise HTTPException(400, "Invalid provider API URL")
    if data.api_key:
        sealed = _seal(data.api_key)
    else:
        sealed = None
    pid = secrets.token_hex(12)
    with db() as c:
        c.execute("INSERT INTO ip_providers(id,name,provider_type,api_base,credential_enc,enabled,sync_state,created) VALUES(?,?,?,?,?,?,?,?)",
                  (pid, data.name.strip(), data.provider_type, base, sealed, int(data.enabled), "manual" if data.provider_type == "manual" else "awaiting_adapter", time.time()))
        audit(c, u["username"], "transit.provider.create", {"provider_id": pid, "type": data.provider_type})
    return {"ok": True, "provider_id": pid, "credential_configured": bool(sealed),
            "message": "Provider saved. Automatic sync is adapter-gated until the provider's official API schema is configured."}

@router.post("/api/admin/providers/status")
def provider_status(data: ProviderStatusIn, authorization: str | None = Header(default=None)):
    u = auth(authorization, ("admin",))
    with db() as c:
        row = c.execute("SELECT id FROM ip_providers WHERE id=?", (data.provider_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Provider not found")
        c.execute("UPDATE ip_providers SET enabled=? WHERE id=?", (int(data.enabled), data.provider_id))
        audit(c, u["username"], "transit.provider.status", {"provider_id": data.provider_id, "enabled": data.enabled})
    return {"ok": True}

@router.post("/api/admin/transit-ips")
def add_transit_ip(data: IPIn, authorization: str | None = Header(default=None)):
    u = auth(authorization, ("admin",))
    try:
        addr = ipaddress.ip_interface(data.address if "/" in data.address else data.address + ("/" + str(data.prefix) if data.prefix is not None else ("/32" if ":" not in data.address else "/128")))
        gateway = ipaddress.ip_address(data.gateway) if data.gateway else None
    except ValueError as e:
        raise HTTPException(400, "Invalid IP address, prefix or gateway") from e
    prefix = data.prefix if data.prefix is not None else addr.network.prefixlen
    if gateway and gateway.version != addr.version:
        raise HTTPException(400, "Gateway IP version must match the transit IP")
    iid = secrets.token_hex(12)
    with db() as c:
        p = c.execute("SELECT id FROM ip_providers WHERE id=? AND enabled=1", (data.provider_id,)).fetchone()
        if not p:
            raise HTTPException(404, "Enabled provider not found")
        try:
            c.execute("INSERT INTO transit_ips(id,provider_id,address,version,prefix,gateway,status,notes,created) VALUES(?,?,?,?,?,?, 'available',?,?)",
                      (iid, data.provider_id, str(addr.ip), addr.version, prefix, str(gateway or ""), data.notes.strip(), time.time()))
        except Exception as e:
            if "UNIQUE" in str(e).upper():
                raise HTTPException(409, "This IP already exists in inventory")
            raise
        audit(c, u["username"], "transit.ip.add", {"ip_id": iid, "address": str(addr.ip), "provider_id": data.provider_id})
    return {"ok": True, "ip_id": iid, "address": str(addr.ip), "status": "available"}

@router.get("/api/admin/transit-ips")
def admin_transit_ips(authorization: str | None = Header(default=None)):
    auth(authorization, ("admin",))
    with db() as c:
        rows = c.execute("""SELECT i.*,p.name AS provider_name,a.customer_id,a.status AS assignment_status
          FROM transit_ips i JOIN ip_providers p ON p.id=i.provider_id
          LEFT JOIN transit_ip_assignments a ON a.ip_id=i.id ORDER BY i.created DESC""").fetchall()
        return {"ips": [dict(x) for x in rows]}

@router.post("/api/admin/transit-ips/assign")
def assign_transit_ip(data: AssignIPIn, authorization: str | None = Header(default=None)):
    u = auth(authorization, ("admin",))
    with db() as c:
        iprow = c.execute("SELECT * FROM transit_ips WHERE id=? AND status='available'", (data.ip_id,)).fetchone()
        customer = c.execute("SELECT id FROM customers WHERE id=? AND status='active'", (data.customer_id,)).fetchone()
        if not iprow:
            raise HTTPException(404, "Available transit IP not found")
        if not customer:
            raise HTTPException(404, "Active customer not found")
        aid = secrets.token_hex(12)
        c.execute("INSERT INTO transit_ip_assignments(id,ip_id,customer_id,assigned_by,created) VALUES(?,?,?,?,?)",
                  (aid, data.ip_id, data.customer_id, u["id"], time.time()))
        c.execute("UPDATE transit_ips SET status='assigned' WHERE id=?", (data.ip_id,))
        audit(c, u["username"], "transit.ip.assign", {"ip_id": data.ip_id, "customer_id": data.customer_id})
    return {"ok": True, "assignment_id": aid, "status": "assigned"}

@router.post("/api/admin/transit-ips/revoke")
def revoke_transit_ip(data: AssignIPIn, authorization: str | None = Header(default=None)):
    u = auth(authorization, ("admin",))
    with db() as c:
        row = c.execute("SELECT id FROM transit_ip_assignments WHERE ip_id=? AND customer_id=? AND status='active'", (data.ip_id, data.customer_id)).fetchone()
        if not row:
            raise HTTPException(404, "Active IP assignment not found")
        c.execute("UPDATE transit_ip_assignments SET status='revoked' WHERE id=?", (row["id"],))
        c.execute("UPDATE transit_ips SET status='available' WHERE id=?", (data.ip_id,))
        audit(c, u["username"], "transit.ip.revoke", {"ip_id": data.ip_id, "customer_id": data.customer_id})
    return {"ok": True, "status": "available"}

@router.get("/api/customer/transit-ips")
def customer_transit_ips(authorization: str | None = Header(default=None)):
    u = auth(authorization, ("customer",))
    with db() as c:
        customer = c.execute("SELECT id FROM customers WHERE user_id=? AND status='active'", (u["id"],)).fetchone()
        if not customer:
            raise HTTPException(403, "Customer account is not active")
        rows = c.execute("""SELECT i.address,i.version,i.prefix,i.gateway,i.status,p.name AS provider_name,a.created AS assigned_at
          FROM transit_ip_assignments a JOIN transit_ips i ON i.id=a.ip_id JOIN ip_providers p ON p.id=i.provider_id
          WHERE a.customer_id=? AND a.status='active' ORDER BY a.created DESC""", (customer["id"],)).fetchall()
        return {"ips": [dict(x) for x in rows]}

@router.get("/api/admin/providers/{provider_id}/sync-status")
def provider_sync_status(provider_id: str, authorization: str | None = Header(default=None)):
    auth(authorization, ("admin",))
    with db() as c:
        p = c.execute("SELECT id,name,provider_type,api_base,enabled,sync_state,last_sync,CASE WHEN credential_enc IS NULL OR credential_enc='' THEN 0 ELSE 1 END AS credential_configured FROM ip_providers WHERE id=?", (provider_id,)).fetchone()
        if not p:
            raise HTTPException(404, "Provider not found")
        d = dict(p)
        d["automatic_sync"] = False
        d["detail"] = "Provider adapter is not enabled. Configure and test the official API schema before syncing or provisioning."
        return d

@router.get("/transit-admin")
def transit_admin_page():
    from fastapi.responses import FileResponse
    return FileResponse(os.path.join(os.path.dirname(__file__), "..", "web", "transit-admin.html"))

@router.get("/customer/transit")
def customer_transit_page():
    from fastapi.responses import FileResponse
    return FileResponse(os.path.join(os.path.dirname(__file__), "..", "web", "customer-transit.html"))
