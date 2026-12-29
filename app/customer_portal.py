"""Customer accounts, tenant isolation, plan catalogue and manual subscription foundation."""
import secrets, time, os
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from app.server import app, db, auth, pw_hash, audit, parse_ranges, node_view

router=APIRouter()
with db() as c:
    cols={r[1] for r in c.execute("PRAGMA table_info(nodes)").fetchall()}
    if "customer_id" not in cols: c.execute("ALTER TABLE nodes ADD COLUMN customer_id TEXT")
    c.executescript("""
    CREATE TABLE IF NOT EXISTS customers(id TEXT PRIMARY KEY,user_id TEXT UNIQUE NOT NULL,reseller_id TEXT,full_name TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'active',created REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS plans(id TEXT PRIMARY KEY,name TEXT NOT NULL,price_minor INTEGER NOT NULL,currency TEXT NOT NULL,port_limit INTEGER NOT NULL,bandwidth_gb INTEGER NOT NULL,enabled INTEGER NOT NULL DEFAULT 1,created REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS subscriptions(id TEXT PRIMARY KEY,customer_id TEXT NOT NULL,plan_id TEXT NOT NULL,status TEXT NOT NULL,starts_at REAL NOT NULL,ends_at REAL,created REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS invoices(id TEXT PRIMARY KEY,customer_id TEXT NOT NULL,subscription_id TEXT NOT NULL,amount_minor INTEGER NOT NULL,currency TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pending',created REAL NOT NULL,paid_at REAL);
    """)
    if not c.execute("SELECT 1 FROM plans LIMIT 1").fetchone():
        c.execute("INSERT INTO plans VALUES(?,?,?,?,?,?,1,?)",("starter","Starter",0,"INR",5,100,time.time()))
        c.execute("INSERT INTO plans VALUES(?,?,?,?,?,?,1,?)",("pro","Pro",49900,"INR",25,1000,time.time()))

class CustomerIn(BaseModel):
    username:str=Field(min_length=3,max_length=48,pattern=r"^[a-zA-Z0-9_.-]+$")
    password:str=Field(min_length=12,max_length=128)
    full_name:str=Field(min_length=1,max_length=100)
    plan_id:str="starter"
class PublicRegistrationIn(BaseModel):
    username:str=Field(min_length=3,max_length=48,pattern=r"^[a-zA-Z0-9_.-]+$")
    password:str=Field(min_length=12,max_length=128)
    full_name:str=Field(min_length=1,max_length=100)
    plan_id:str="starter"

class RegistrationStatusIn(BaseModel):
    customer_id:str
    status:str=Field(pattern=r"^(active|rejected|suspended)$")

class PlanIn(BaseModel):
    id:str=Field(min_length=2,max_length=32,pattern=r"^[a-z0-9_-]+$")
    name:str=Field(min_length=2,max_length=64)
    price_minor:int=Field(ge=0,le=100000000)
    currency:str=Field(default="INR",pattern=r"^[A-Z]{3}$")
    port_limit:int=Field(ge=1,le=65535)
    bandwidth_gb:int=Field(ge=1,le=1000000)
class AssignCustomerNode(BaseModel):
    customer_id:str
    node_id:str
class SubscriptionIn(BaseModel):
    customer_id:str
    plan_id:str
    status:str=Field(default="active",pattern=r"^(active|pending|suspended|cancelled)$")
    days:int=Field(default=30,ge=1,le=3650)

def customer_row(c,cid):
    return c.execute("SELECT * FROM customers WHERE id=? AND status='active'",(cid,)).fetchone()

@router.post("/api/register")
def public_register(data:PublicRegistrationIn):
    if os.getenv("ZENXCLOUD_REGISTRATION_ENABLED", "true").lower() not in ("1","true","yes","on"):
        raise HTTPException(403,"Public registration is currently closed")
    with db() as c:
        plan=c.execute("SELECT id,price_minor,currency FROM plans WHERE id=? AND enabled=1",(data.plan_id,)).fetchone()
        if not plan: raise HTTPException(404,"Plan not found")
        if c.execute("SELECT 1 FROM users WHERE username=?",(data.username,)).fetchone(): raise HTTPException(409,"Username already exists")
        uid=secrets.token_hex(12); cid=secrets.token_hex(12); salt,pwhash=pw_hash(data.password); now=time.time()
        approval=os.getenv("ZENXCLOUD_REGISTRATION_APPROVAL","true").lower() in ("1","true","yes","on")
        status="pending" if approval else "active"
        c.execute("INSERT INTO users(id,username,role,salt,pwhash,created,enabled) VALUES(?,?,?,?,?,?,1)",(uid,data.username,"customer",salt,pwhash,now))
        c.execute("INSERT INTO customers VALUES(?,?,?,?,?,?)",(cid,uid,None,data.full_name,status,now))
        sid=secrets.token_hex(12); sub_status="pending" if approval or plan["price_minor"]>0 else "active"
        c.execute("INSERT INTO subscriptions VALUES(?,?,?,?,?,?,?)",(sid,cid,data.plan_id,sub_status,now,now+30*86400,now))
        inv=secrets.token_hex(12); inv_status="pending" if plan["price_minor"]>0 else ("pending" if approval else "paid")
        c.execute("INSERT INTO invoices VALUES(?,?,?,?,?,?,?,?)",(inv,cid,sid,plan["price_minor"],plan["currency"],inv_status,now,None if inv_status=="pending" else now))
        audit(c,data.username,"customer.register",{"customer_id":cid,"approval_required":approval})
        return {"ok":True,"status":status,"approval_required":approval,"message":"Registration submitted. Wait for administrator approval." if approval else "Account created. You can now sign in."}

@router.get("/api/admin/registrations")
def pending_registrations(authorization:str|None=Header(default=None)):
    auth(authorization,("admin",))
    with db() as c:
        rows=c.execute("SELECT c.id AS customer_id,c.full_name,c.status,c.created,u.id AS user_id,u.username FROM customers c JOIN users u ON u.id=c.user_id WHERE c.status='pending' ORDER BY c.created").fetchall()
        return {"registrations":[dict(x) for x in rows]}

@router.post("/api/admin/registrations/status")
def registration_status(data:RegistrationStatusIn,authorization:str|None=Header(default=None)):
    u=auth(authorization,("admin",))
    with db() as c:
        row=c.execute("SELECT c.*,u.id AS uid FROM customers c JOIN users u ON u.id=c.user_id WHERE c.id=?",(data.customer_id,)).fetchone()
        if not row: raise HTTPException(404,"Registration not found")
        c.execute("UPDATE customers SET status=? WHERE id=?",(data.status,data.customer_id))
        if data.status in ("rejected","suspended"):
            c.execute("UPDATE users SET enabled=0 WHERE id=?",(row["uid"],)); c.execute("DELETE FROM sessions WHERE user_id=?",(row["uid"],))
        else:
            c.execute("UPDATE users SET enabled=1 WHERE id=?",(row["uid"],))
            c.execute("UPDATE subscriptions SET status='active' WHERE customer_id=? AND status='pending' AND plan_id IN (SELECT id FROM plans WHERE price_minor=0)",(data.customer_id,))
        audit(c,u["username"],"customer.registration.status",{"customer_id":data.customer_id,"status":data.status})
        return {"ok":True,"status":data.status}

@router.get("/api/plans")
def plans():
    with db() as c:
        return {"plans":[dict(x) for x in c.execute("SELECT id,name,price_minor,currency,port_limit,bandwidth_gb FROM plans WHERE enabled=1 ORDER BY price_minor").fetchall()]}

@router.post("/api/plans")
def create_plan(data:PlanIn,authorization:str|None=Header(default=None)):
    u=auth(authorization,("admin",))
    with db() as c:
        if c.execute("SELECT 1 FROM plans WHERE id=?",(data.id,)).fetchone(): raise HTTPException(409,"Plan ID already exists")
        c.execute("INSERT INTO plans(id,name,price_minor,currency,port_limit,bandwidth_gb,created) VALUES(?,?,?,?,?,?,?)",(data.id,data.name,data.price_minor,data.currency,data.port_limit,data.bandwidth_gb,time.time()))
        audit(c,u["username"],"plan.create",{"plan_id":data.id})
        return {"ok":True,"plan_id":data.id}

@router.get("/api/customers")
def list_customers(authorization:str|None=Header(default=None)):
    u=auth(authorization,("admin","reseller"))
    with db() as c:
        if u["role"]=="admin": rows=c.execute("SELECT c.*,u.username FROM customers c JOIN users u ON u.id=c.user_id ORDER BY c.created DESC").fetchall()
        else: rows=c.execute("SELECT c.*,u.username FROM customers c JOIN users u ON u.id=c.user_id WHERE c.reseller_id=? ORDER BY c.created DESC",(u["id"],)).fetchall()
        return {"customers":[dict(x) for x in rows]}

@router.post("/api/customers")
def create_customer(data:CustomerIn,authorization:str|None=Header(default=None)):
    u=auth(authorization,("admin","reseller"))
    with db() as c:
        plan=c.execute("SELECT id,price_minor,currency FROM plans WHERE id=? AND enabled=1",(data.plan_id,)).fetchone()
        if not plan: raise HTTPException(404,"Plan not found")
        if c.execute("SELECT 1 FROM users WHERE username=?",(data.username,)).fetchone(): raise HTTPException(409,"Username already exists")
        uid=secrets.token_hex(12); cid=secrets.token_hex(12); salt,pwhash=pw_hash(data.password)
        c.execute("INSERT INTO users(id,username,role,salt,pwhash,created) VALUES(?,?,?,?,?,?)",(uid,data.username,"customer",salt,pwhash,time.time()))
        c.execute("INSERT INTO customers VALUES(?,?,?,?,?,?)",(cid,uid,u["id"] if u["role"]=="reseller" else None,data.full_name,"active",time.time()))
        sid=secrets.token_hex(12); now=time.time()
        sub_status="active" if plan["price_minor"]==0 else "pending"
        c.execute("INSERT INTO subscriptions VALUES(?,?,?,?,?,?,?)",(sid,cid,data.plan_id,sub_status,now,now+30*86400,now))
        invoice=secrets.token_hex(12)
        inv_status="paid" if plan["price_minor"]==0 else "pending"
        c.execute("INSERT INTO invoices VALUES(?,?,?,?,?,?,?,?)",(invoice,cid,sid,plan["price_minor"],plan["currency"],inv_status,now,now if inv_status=="paid" else None))
        audit(c,u["username"],"customer.create",{"customer_id":cid,"username":data.username})
        return {"ok":True,"customer":{"id":cid,"username":data.username,"full_name":data.full_name},"initial_invoice_id":invoice,"note":"Invoice is pending; no payment has been collected."}

@router.post("/api/customers/assign-node")
def assign_customer_node(data:AssignCustomerNode,authorization:str|None=Header(default=None)):
    u=auth(authorization,("admin","reseller"))
    with db() as c:
        cust=customer_row(c,data.customer_id)
        n=c.execute("SELECT * FROM nodes WHERE id=? AND enabled=1",(data.node_id,)).fetchone()
        if not cust or not n: raise HTTPException(404,"Customer or node not found")
        if u["role"]=="reseller" and (cust["reseller_id"]!=u["id"] or n["reseller_id"]!=u["id"]): raise HTTPException(403,"Customer and node must belong to your reseller account")
        if n["customer_id"] and n["customer_id"]!=cust["user_id"]: raise HTTPException(409,"Node is already assigned to another customer")
        c.execute("UPDATE nodes SET customer_id=? WHERE id=?",(cust["user_id"],data.node_id))
        audit(c,u["username"],"customer.assign_node",{"customer_id":data.customer_id,"node_id":data.node_id})
        return {"ok":True}

@router.post("/api/customers/subscription")
def set_subscription(data:SubscriptionIn,authorization:str|None=Header(default=None)):
    u=auth(authorization,("admin",))
    with db() as c:
        cust=customer_row(c,data.customer_id)
        plan=c.execute("SELECT * FROM plans WHERE id=? AND enabled=1",(data.plan_id,)).fetchone()
        if not cust or not plan: raise HTTPException(404,"Customer or plan not found")
        now=time.time(); sid=secrets.token_hex(12)
        c.execute("UPDATE subscriptions SET status='cancelled' WHERE customer_id=? AND status='active'",(data.customer_id,))
        c.execute("INSERT INTO subscriptions VALUES(?,?,?,?,?,?,?)",(sid,data.customer_id,data.plan_id,data.status,now,now+data.days*86400,now))
        inv=secrets.token_hex(12)
        c.execute("INSERT INTO invoices VALUES(?,?,?,?,?,'pending',?,NULL)",(inv,data.customer_id,sid,plan["price_minor"],plan["currency"],now))
        audit(c,u["username"],"subscription.set",{"customer_id":data.customer_id,"plan_id":data.plan_id,"status":data.status})
        return {"ok":True,"subscription_id":sid,"invoice_id":inv,"note":"Manual subscription record only; payment provider is not connected."}

@router.get("/api/customer/overview")
def customer_overview(authorization:str|None=Header(default=None)):
    u=auth(authorization,("customer",))
    with db() as c:
        cust=c.execute("SELECT * FROM customers WHERE user_id=? AND status='active'",(u["id"],)).fetchone()
        if not cust: raise HTTPException(403,"Customer account disabled or missing")
        nodes=c.execute("SELECT * FROM nodes WHERE customer_id=? AND enabled=1",(u["id"],)).fetchall()
        ids=[n["id"] for n in nodes]
        rules=[]
        if ids:
            marks=",".join("?" for _ in ids)
            rules=c.execute(f"SELECT * FROM rules WHERE node_id IN ({marks})",(tuple(ids))).fetchall()
        sub=c.execute("SELECT s.*,p.name AS plan_name,p.price_minor,p.currency,p.port_limit,p.bandwidth_gb FROM subscriptions s JOIN plans p ON p.id=s.plan_id WHERE s.customer_id=? ORDER BY s.created DESC LIMIT 1",(cust["id"],)).fetchone()
        inv=c.execute("SELECT id,amount_minor,currency,status,created FROM invoices WHERE customer_id=? ORDER BY created DESC LIMIT 10",(cust["id"],)).fetchall()
        return {"customer":{"id":cust["id"],"full_name":cust["full_name"],"username":u["username"]},"nodes":[node_view(n) for n in nodes],"rules":[dict(x) for x in rules],"subscription":dict(sub) if sub else None,"invoices":[dict(x) for x in inv]}

app.get("/register")(lambda: FileResponse(os.path.join(os.path.dirname(__file__),"..","web","register.html")))
app.get("/customer")(lambda: FileResponse(os.path.join(os.path.dirname(__file__),"..","web","customer.html")))


app.get("/manage-customers")(lambda: FileResponse(os.path.join(os.path.dirname(__file__),"..","web","manage-customers.html")))

@app.get("/reseller")
def reseller_page():
    return FileResponse(os.path.join(os.path.dirname(__file__), "..", "web", "reseller.html"))


@app.get("/transit")
def transit_reseller_page():
    return FileResponse(os.path.join(os.path.dirname(__file__), "..", "web", "transit.html"))
[exit status 0]