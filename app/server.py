#!/usr/bin/env python3
"""ZenXCloud Routing control plane. Data-plane changes are explicit and auditable."""
import os, sqlite3, secrets, hashlib, hmac, ipaddress, time, json, re, base64, subprocess
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

DB=os.getenv('ZENXCLOUD_DB','./state.sqlite3'); SECRET=os.getenv('ZENXCLOUD_SECRET','')
ADMIN=os.getenv('ZENXCLOUD_ADMIN_USER','admin'); ADMIN_PASS=os.getenv('ZENXCLOUD_ADMIN_PASSWORD','')
PUBLIC_IP=os.getenv('ZENXCLOUD_PUBLIC_IP',''); RESERVED={int(x) for x in os.getenv('ZENXCLOUD_RESERVED_PORTS','2244,7500,17400,17500,20000,51820').split(',') if x.strip().isdigit()}
app=FastAPI(title='ZenXCloud IP Routing',version='0.1.0')

@contextmanager
def db():
    os.makedirs(os.path.dirname(os.path.abspath(DB)),exist_ok=True)
    c=sqlite3.connect(DB,timeout=20); c.row_factory=sqlite3.Row
    c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA foreign_keys=ON')
    try: yield c; c.commit()
    finally: c.close()

def pw_hash(p,s=None):
    s=s or secrets.token_hex(16); return s,hashlib.pbkdf2_hmac('sha256',p.encode(),s.encode(),310000).hex()
def init():
    with db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,username TEXT UNIQUE,role TEXT NOT NULL,salt TEXT NOT NULL,pwhash TEXT NOT NULL,created REAL NOT NULL,enabled INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL,expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS resellers(id TEXT PRIMARY KEY,name TEXT NOT NULL,port_ranges TEXT NOT NULL,key_hash TEXT NOT NULL,created REAL NOT NULL,enabled INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS nodes(id TEXT PRIMARY KEY,name TEXT NOT NULL,token_hash TEXT NOT NULL,token_once TEXT,overlay_ip TEXT NOT NULL,assigned_ports TEXT NOT NULL,reseller_id TEXT,auto_forward INTEGER NOT NULL DEFAULT 0,last_seen REAL NOT NULL DEFAULT 0,hostname TEXT NOT NULL DEFAULT '',enabled INTEGER NOT NULL DEFAULT 1,created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS rules(id TEXT PRIMARY KEY,node_id TEXT NOT NULL,name TEXT NOT NULL,ports TEXT NOT NULL,proto TEXT NOT NULL,local_ip TEXT NOT NULL,local_port INTEGER,enabled INTEGER NOT NULL DEFAULT 1,created REAL NOT NULL,FOREIGN KEY(node_id) REFERENCES nodes(id));
        CREATE TABLE IF NOT EXISTS traffic(id INTEGER PRIMARY KEY AUTOINCREMENT,node_id TEXT NOT NULL,rx_bytes INTEGER NOT NULL,tx_bytes INTEGER NOT NULL,at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,actor TEXT NOT NULL,action TEXT NOT NULL,detail TEXT NOT NULL,at REAL NOT NULL);
        ''')
        user_cols={r[1] for r in c.execute("PRAGMA table_info(users)").fetchall()}
        if 'enabled' not in user_cols: c.execute("ALTER TABLE users ADD COLUMN enabled INTEGER NOT NULL DEFAULT 1")
        node_cols={r[1] for r in c.execute("PRAGMA table_info(nodes)").fetchall()}
        if "wg_public_key" not in node_cols: c.execute("ALTER TABLE nodes ADD COLUMN wg_public_key TEXT")
        for col, ddl in {"node_type":"TEXT NOT NULL DEFAULT 'remote'","public_ip":"TEXT NOT NULL DEFAULT ''","region":"TEXT NOT NULL DEFAULT ''","os_info":"TEXT NOT NULL DEFAULT ''","cpu_count":"INTEGER NOT NULL DEFAULT 0","ram_mb":"INTEGER NOT NULL DEFAULT 0","disk_gb":"INTEGER NOT NULL DEFAULT 0"}.items():
            if col not in node_cols: c.execute(f"ALTER TABLE nodes ADD COLUMN {col} {ddl}")
        if ADMIN_PASS and not c.execute('SELECT 1 FROM users WHERE username=?',(ADMIN,)).fetchone():
            s,h=pw_hash(ADMIN_PASS); c.execute('INSERT INTO users(id,username,role,salt,pwhash,created) VALUES(?,?,?,?,?,?)',(secrets.token_hex(8),ADMIN,'admin',s,h,time.time()))
init()

class Login(BaseModel): username:str; password:str
class NodeIn(BaseModel): name:str=Field(min_length=1,max_length=64); port_count:int=Field(default=100,ge=1,le=20000); assigned_ports:str|None=None; reseller_id:str|None=None; auto_forward:bool=False; node_type:str=Field(default='remote',pattern=r'^(local|remote)$'); public_ip:str=Field(default='',max_length=64); region:str=Field(default='',max_length=100)
class ResellerIn(BaseModel): name:str=Field(min_length=1,max_length=64); assigned_ports:str
class RuleIn(BaseModel): node_id:str; name:str='Forward'; ports:str; proto:str='tcp'; local_ip:str='127.0.0.1'; local_port:int|None=None
class AssignIn(BaseModel): node_id:str; assigned_ports:str
class ToggleIn(BaseModel): id:str; enabled:bool|None=None
class Heartbeat(BaseModel): hostname:str=''; rx_bytes:int=0; tx_bytes:int=0; listening_ports:list[dict]=[]; public_ip:str=''; os_info:str=''; cpu_count:int=0; ram_mb:int=0; disk_gb:int=0
class WireGuardRegister(BaseModel): public_key:str

def parse_ranges(spec):
    if not isinstance(spec,str) or not spec.strip(): raise ValueError('Port range required')
    out=[]
    for part in spec.replace('–','-').replace('—','-').split(','):
        part=part.strip(); m=re.fullmatch(r'(\d+)(?:\s*-\s*(\d+))?',part)
        if not m: raise ValueError('Invalid port range')
        a=int(m.group(1)); b=int(m.group(2) or a)
        if a<1 or b>65535 or a>b: raise ValueError('Ports must be between 1 and 65535')
        if any(a<=p<=b for p in RESERVED): raise ValueError('Range includes a reserved system port')
        out.append((a,b))
    out.sort(); merged=[]
    for a,b in out:
        if merged and a<=merged[-1][1]+1: merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
        else: merged.append((a,b))
    return merged

def fmt_ranges(rs): return ','.join(str(a) if a==b else f'{a}-{b}' for a,b in rs)
def overlap(a,b): return any(max(x[0],y[0])<=min(x[1],y[1]) for x in a for y in b)
def token_hash(t): return hashlib.sha256(t.encode()).hexdigest()
def audit(c,actor,action,detail): c.execute('INSERT INTO audit(actor,action,detail,at) VALUES(?,?,?,?)',(actor,action,json.dumps(detail),time.time()))
def auth(authorization:str|None, roles=('admin','reseller','customer')):
    if not authorization or not authorization.startswith('Bearer '): raise HTTPException(401,'Authentication required')
    digest=token_hash(authorization[7:])
    with db() as c:
        s=c.execute('SELECT user_id,expires FROM sessions WHERE token_hash=?',(digest,)).fetchone()
        if s and s['expires']>time.time():
            u=c.execute('SELECT id,username,role,enabled FROM users WHERE id=?',(s['user_id'],)).fetchone()
            if u and u['enabled'] and u['role'] in roles: return dict(u)
        r=c.execute('SELECT id,name FROM resellers WHERE key_hash=? AND enabled=1',(digest,)).fetchone()
        if r and 'reseller' in roles: return {'id':r['id'],'username':r['name'],'role':'reseller'}
    raise HTTPException(401,'Invalid or expired credentials')
def node_auth(token):
    with db() as c:
        n=c.execute('SELECT * FROM nodes WHERE token_hash=? AND enabled=1',(token_hash(token),)).fetchone()
        if not n: raise HTTPException(401,'Invalid node token')
        return dict(n)
def ensure_free(c,rs,exclude_node=None,exclude_reseller=None):
    for row in c.execute('SELECT id,assigned_ports FROM nodes WHERE enabled=1').fetchall():
        if row['id']!=exclude_node and overlap(rs,parse_ranges(row['assigned_ports'])): raise HTTPException(409,'Port allocation overlaps an existing node')
    for row in c.execute('SELECT id,port_ranges FROM resellers WHERE enabled=1').fetchall():
        if row['id']!=exclude_reseller and overlap(rs,parse_ranges(row['port_ranges'])): raise HTTPException(409,'Port allocation overlaps a reseller pool')

def allocate_overlay(c):
    # Pick a unique address from the reserved overlay range; never derive it from a short random ID.
    for _ in range(1000):
        candidate=f"10.77.{secrets.randbelow(254)+1}.{secrets.randbelow(253)+2}"
        if not c.execute("SELECT 1 FROM nodes WHERE overlay_ip=? AND enabled=1",(candidate,)).fetchone():
            return candidate
    raise HTTPException(503,"No free overlay address available")

def node_view(n):
    d=dict(n); d.pop('token_hash',None); d.pop('token_once',None); d['online']=bool(d.get('last_seen') and d['last_seen']>time.time()-90); return d

@app.get('/')
def home(): return FileResponse(os.path.join(os.path.dirname(__file__),'..','web','index.html'))
@app.get('/health')
def health(): return {'ok':True,'service':'zenxcloud-routing','version':'0.1.0'}
@app.post('/api/login')
def login(data:Login):
    with db() as c:
        u=c.execute('SELECT * FROM users WHERE username=?',(data.username,)).fetchone()
        if not u or not u['enabled'] or not hmac.compare_digest(pw_hash(data.password,u['salt'])[1],u['pwhash']): raise HTTPException(401,'Invalid login')
        raw=secrets.token_urlsafe(40); c.execute('INSERT INTO sessions VALUES(?,?,?)',(token_hash(raw),u['id'],time.time()+43200)); audit(c,u['username'],'login',{})
        return {'token':raw,'expires_in':43200,'role':u['role']}
@app.get('/api/overview')
def overview(authorization:str|None=Header(default=None)):
    u=auth(authorization)
    with db() as c:
        nodes=c.execute('SELECT * FROM nodes WHERE enabled=1').fetchall(); rules=c.execute('SELECT * FROM rules').fetchall()
        if u['role']=='reseller': nodes=[n for n in nodes if n['reseller_id']==u['id']]; rules=[r for r in rules if any(n['id']==r['node_id'] for n in nodes)]
        elif u['role']=='customer': nodes=[n for n in nodes if n['customer_id']==u['id']]; rules=[r for r in rules if any(n['id']==r['node_id'] for n in nodes)]
        return {'gateway_ip':PUBLIC_IP,'mode':'reseller' if u['role']=='reseller' else 'shared','nodes':[node_view(n) for n in nodes],'rules':[dict(r) for r in rules],'counts':{'nodes':len(nodes),'rules':len(rules)}}
@app.get('/api/nodes')
def list_nodes(authorization:str|None=Header(default=None)):
    u=auth(authorization)
    with db() as c:
        q='SELECT * FROM nodes'; args=()
        if u['role']=='reseller': q+=' WHERE reseller_id=?'; args=(u['id'],)
        elif u['role']=='customer': q+=' WHERE customer_id=?'; args=(u['id'],)
        return {'nodes':[node_view(n) for n in c.execute(q,args).fetchall()]}
@app.post('/api/nodes')
def create_node(data:NodeIn,authorization:str|None=Header(default=None)):
    u=auth(authorization,('admin','reseller'))
    if u['role']=='reseller' and data.reseller_id: raise HTTPException(403,'Resellers cannot assign another reseller')
    rid=data.reseller_id if u['role']=='admin' else u['id']
    if data.public_ip:
        try: ipaddress.ip_address(data.public_ip)
        except ValueError: raise HTTPException(400,'Invalid node public IP address')
    with db() as c:
        pool=None
        if rid:
            pool=c.execute('SELECT * FROM resellers WHERE id=? AND enabled=1',(rid,)).fetchone()
            if not pool: raise HTTPException(404,'Reseller pool not found')
        if data.assigned_ports: spec=fmt_ranges(parse_ranges(data.assigned_ports))
        else:
            if not pool: raise HTTPException(400,'For gateway nodes, provide an explicit assigned_ports range')
            poolrs=parse_ranges(pool['port_ranges']); need=data.port_count; start=None
            for a,b in poolrs:
                for x in range(a,b-need+2):
                    candidate=[(x,x+need-1)]
                    try: ensure_free(c,candidate,exclude_reseller=rid)
                    except HTTPException: continue
                    start=x; break
                if start is not None: break
            if start is None: raise HTTPException(409,'No contiguous free port block in reseller pool')
            spec=f'{start}-{start+need-1}'
        rs=parse_ranges(spec)
        if pool and not all(any(a>=x and b<=y for x,y in parse_ranges(pool['port_ranges'])) for a,b in rs): raise HTTPException(403,'Node ports must be inside reseller pool')
        if u['role']=='admin': ensure_free(c,rs,exclude_reseller=rid)
        else:
            for n in c.execute('SELECT assigned_ports FROM nodes WHERE reseller_id=? AND enabled=1',(rid,)).fetchall():
                if overlap(rs,parse_ranges(n['assigned_ports'])): raise HTTPException(409,'Port allocation overlaps another VPS')
        nid=secrets.token_hex(8); raw=secrets.token_urlsafe(32); overlay=allocate_overlay(c)
        c.execute('INSERT INTO nodes(id,name,token_hash,overlay_ip,assigned_ports,reseller_id,auto_forward,created,node_type,public_ip,region) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(nid,data.name,token_hash(raw),overlay,spec,rid,int(data.auto_forward),time.time(),data.node_type,data.public_ip.strip(),data.region.strip()))
        audit(c,u['username'],'node.create',{'node_id':nid,'ports':spec})
        return {'node':{'id':nid,'name':data.name,'node_type':data.node_type,'public_ip':data.public_ip,'region':data.region,'overlay_ip':overlay,'assigned_ports':spec,'reseller_id':rid},'node_token':raw,'gateway_ip':PUBLIC_IP,'install_command':f'ZENXCLOUD_TOKEN={raw} ZENXCLOUD_CONTROL_URL={os.getenv("ZENXCLOUD_PUBLIC_URL", "https://YOUR_PANEL_DOMAIN")} ZENXCLOUD_REPO_REF={os.getenv("ZENXCLOUD_REPO_REF", "main")} bash <(curl -fsSL https://raw.githubusercontent.com/sureshkumak26-art/ZenXCloud-IP-Routing/{os.getenv("ZENXCLOUD_REPO_REF", "main")}/scripts/one-click-node.sh)'}
@app.post('/api/nodes/assign')
def assign(data:AssignIn,authorization:str|None=Header(default=None)):
    u=auth(authorization,('admin','reseller'))
    with db() as c:
        n=c.execute('SELECT * FROM nodes WHERE id=?',(data.node_id,)).fetchone()
        if not n: raise HTTPException(404,'Node not found')
        if u['role']=='reseller' and n['reseller_id']!=u['id']: raise HTTPException(403,'Forbidden')
        if u['role']=='customer' and n['customer_id']!=u['id']: raise HTTPException(403,'Forbidden')
        rs=parse_ranges(data.assigned_ports)
        if n['reseller_id']:
            p=c.execute('SELECT port_ranges FROM resellers WHERE id=?',(n['reseller_id'],)).fetchone()
            if not p or not all(any(a>=x and b<=y for x,y in parse_ranges(p['port_ranges'])) for a,b in rs): raise HTTPException(403,'Outside reseller pool')
        ensure_free(c,rs,exclude_node=n['id'],exclude_reseller=n['reseller_id'])
        spec=fmt_ranges(rs); c.execute('UPDATE nodes SET assigned_ports=? WHERE id=?',(spec,n['id'])); audit(c,u['username'],'node.assign',{'node_id':n['id'],'ports':spec}); return {'ok':True,'assigned_ports':spec}
@app.post('/api/nodes/delete')
def delete_node(data:ToggleIn,authorization:str|None=Header(default=None)):
    u=auth(authorization,('admin','reseller'))
    with db() as c:
        n=c.execute('SELECT * FROM nodes WHERE id=?',(data.id,)).fetchone()
        if not n: raise HTTPException(404,'Node not found')
        if u['role']=='reseller' and n['reseller_id']!=u['id']: raise HTTPException(403,'Forbidden')
        peer=n['wg_public_key']
        c.execute('UPDATE nodes SET enabled=0,token_hash=? WHERE id=?',(token_hash(secrets.token_urlsafe(32)),n['id']))
        c.execute('DELETE FROM rules WHERE node_id=?',(n['id'],))
        audit(c,u['username'],'node.revoke',{'node_id':n['id']})
    peer_removed=False; warning=None
    if peer:
        iface=os.getenv('ZENXCLOUD_WG_INTERFACE','wg0')
        if subprocess.run(['wg','show',iface],capture_output=True).returncode==0:
            rm=subprocess.run(['wg','set',iface,'peer',peer,'remove'],capture_output=True,text=True)
            if rm.returncode==0:
                saved=subprocess.run(['wg-quick','save',iface],capture_output=True,text=True)
                peer_removed=saved.returncode==0
                if not peer_removed: warning='Peer removed from the running interface but persistence failed; inspect gateway WireGuard configuration.'
            else: warning='Node revoked in the control plane, but WireGuard peer removal failed.'
        else: warning='Node revoked in the control plane; WireGuard interface is not running, so inspect persisted peer configuration.'
    return {'ok':True,'wireguard_peer_removed':peer_removed if peer else None,'warning':warning}
@app.post('/api/rules')
def create_rule(data:RuleIn,authorization:str|None=Header(default=None)):
    u=auth(authorization)
    if data.proto not in ('tcp','udp','both'): raise HTTPException(400,'proto must be tcp, udp or both')
    ipaddress.ip_address(data.local_ip)
    with db() as c:
        n=c.execute('SELECT * FROM nodes WHERE id=? AND enabled=1',(data.node_id,)).fetchone()
        if not n: raise HTTPException(404,'Node not found')
        if u['role']=='reseller' and n['reseller_id']!=u['id']: raise HTTPException(403,'Forbidden')
        allowed=parse_ranges(n['assigned_ports']); requested=parse_ranges(data.ports)
        if not all(any(a>=x and b<=y for x,y in allowed) for a,b in requested): raise HTTPException(403,'Rule exceeds node port allocation')
        existing=c.execute('SELECT ports FROM rules WHERE node_id=? AND enabled=1',(n['id'],)).fetchall()
        if any(overlap(requested,parse_ranges(x['ports'])) for x in existing): raise HTTPException(409,'Forwarding rule overlaps an existing rule on this node')
        if u['role']=='customer':
            cust=c.execute("SELECT id FROM customers WHERE user_id=? AND status='active'",(u['id'],)).fetchone()
            if not cust: raise HTTPException(403,'Customer account is not active')
            sub=c.execute("SELECT p.port_limit FROM subscriptions s JOIN plans p ON p.id=s.plan_id WHERE s.customer_id=? AND s.status='active' AND (s.ends_at IS NULL OR s.ends_at>?) ORDER BY s.created DESC LIMIT 1",(cust['id'],time.time())).fetchone()
            if not sub: raise HTTPException(403,'No active subscription')
            used=0
            for rr in c.execute("SELECT r.ports FROM rules r JOIN nodes n ON n.id=r.node_id WHERE n.customer_id=? AND r.enabled=1",(u['id'],)).fetchall():
                used += sum(b-a+1 for a,b in parse_ranges(rr['ports']))
            requested_count=sum(b-a+1 for a,b in requested)
            if used+requested_count>sub['port_limit']: raise HTTPException(403,'Your plan port limit would be exceeded')
        if data.local_port is not None and not 1<=data.local_port<=65535: raise HTTPException(400,'Invalid local port')
        rid=secrets.token_hex(8); c.execute('INSERT INTO rules VALUES(?,?,?,?,?,?,?,?,?)',(rid,n['id'],data.name,fmt_ranges(requested),data.proto,data.local_ip,data.local_port,1,time.time())); audit(c,u['username'],'rule.create',{'rule_id':rid,'node_id':n['id']}); return {'ok':True,'rule_id':rid}
@app.post('/api/rules/toggle')
def toggle_rule(data:ToggleIn,authorization:str|None=Header(default=None)):
    u=auth(authorization)
    with db() as c:
        r=c.execute('SELECT r.*,n.reseller_id,n.customer_id FROM rules r JOIN nodes n ON n.id=r.node_id WHERE r.id=?',(data.id,)).fetchone()
        if not r: raise HTTPException(404,'Rule not found')
        if u['role']=='reseller' and r['reseller_id']!=u['id']: raise HTTPException(403,'Forbidden')
        if u['role']=='customer' and r['customer_id']!=u['id']: raise HTTPException(403,'Forbidden')
        en=1-int(r['enabled']) if data.enabled is None else int(data.enabled); c.execute('UPDATE rules SET enabled=? WHERE id=?',(en,data.id)); audit(c,u['username'],'rule.toggle',{'id':data.id,'enabled':en}); return {'ok':True,'enabled':bool(en)}
@app.post('/api/rules/delete')
def delete_rule(data:ToggleIn,authorization:str|None=Header(default=None)):
    u=auth(authorization)
    with db() as c:
        r=c.execute('SELECT r.*,n.reseller_id,n.customer_id FROM rules r JOIN nodes n ON n.id=r.node_id WHERE r.id=?',(data.id,)).fetchone()
        if not r: raise HTTPException(404,'Rule not found')
        if u['role']=='reseller' and r['reseller_id']!=u['id']: raise HTTPException(403,'Forbidden')
        c.execute('DELETE FROM rules WHERE id=?',(data.id,)); audit(c,u['username'],'rule.delete',{'id':data.id}); return {'ok':True}
@app.post('/api/resellers')
def create_reseller(data:ResellerIn,authorization:str|None=Header(default=None)):
    u=auth(authorization,('admin',)); rs=parse_ranges(data.assigned_ports)
    with db() as c:
        ensure_free(c,rs); rid=secrets.token_hex(8); key=secrets.token_urlsafe(36)
        c.execute('INSERT INTO resellers(id,name,port_ranges,key_hash,created) VALUES(?,?,?,?,?)',(rid,data.name,fmt_ranges(rs),token_hash(key),time.time())); audit(c,u['username'],'reseller.create',{'id':rid,'ports':fmt_ranges(rs)}); return {'reseller':{'id':rid,'name':data.name,'assigned_ports':fmt_ranges(rs)},'api_key':key}
@app.get('/api/resellers')
def list_resellers(authorization:str|None=Header(default=None)):
    auth(authorization,('admin',))
    with db() as c: return {'resellers':[dict(x) for x in c.execute('SELECT id,name,port_ranges,created,enabled FROM resellers').fetchall()]}

@app.post('/api/node/wireguard/register')
def register_wireguard(data:WireGuardRegister,authorization:str|None=Header(default=None)):
    if not authorization or not authorization.startswith('Bearer '): raise HTTPException(401,'Node token required')
    n=node_auth(authorization[7:])
    key=data.public_key.strip()
    try:
        raw=base64.b64decode(key,validate=True)
        if len(raw)!=32: raise ValueError()
    except Exception: raise HTTPException(400,'Invalid WireGuard public key')
    iface=os.getenv('ZENXCLOUD_WG_INTERFACE','wg0')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,15}',iface): raise HTTPException(500,'Invalid gateway WireGuard interface configuration')
    with db() as c:
        used=c.execute('SELECT id FROM nodes WHERE wg_public_key=? AND id<>? AND enabled=1',(key,n['id'])).fetchone()
        if used: raise HTTPException(409,'WireGuard public key is already registered to another node')
    check=subprocess.run(['wg','show',iface],capture_output=True,text=True)
    if check.returncode!=0: raise HTTPException(503,'Gateway WireGuard interface is not running; configure the gateway tunnel first')
    add=subprocess.run(['wg','set',iface,'peer',key,'allowed-ips',n['overlay_ip']+'/32'],capture_output=True,text=True)
    if add.returncode!=0: raise HTTPException(503,'Could not add WireGuard peer: '+(add.stderr.strip()[:300] or 'wg set failed'))
    save=subprocess.run(['wg-quick','save',iface],capture_output=True,text=True)
    if save.returncode!=0:
        subprocess.run(['wg','set',iface,'peer',key,'remove'],capture_output=True,text=True)
        raise HTTPException(503,'Peer added temporarily but could not be persisted; check gateway service permissions')
    with db() as c:
        c.execute('UPDATE nodes SET wg_public_key=? WHERE id=?',(key,n['id']))
        audit(c,n['name'],'node.wireguard.register',{'node_id':n['id'],'overlay_ip':n['overlay_ip']})
    return {'ok':True,'overlay_ip':n['overlay_ip'],'interface':iface,'persistent':True}

@app.post('/api/node/heartbeat')
def heartbeat(data:Heartbeat,authorization:str|None=Header(default=None)):
    if not authorization or not authorization.startswith('Bearer '): raise HTTPException(401,'Node token required')
    n=node_auth(authorization[7:])
    if data.public_ip:
        try: ipaddress.ip_address(data.public_ip)
        except ValueError: raise HTTPException(400,'Invalid heartbeat public IP address')
    with db() as c:
        c.execute("UPDATE nodes SET last_seen=?,hostname=?,public_ip=CASE WHEN ? != '' THEN ? ELSE public_ip END,os_info=?,cpu_count=?,ram_mb=?,disk_gb=? WHERE id=?",(time.time(),data.hostname[:128],data.public_ip,data.public_ip,data.os_info[:160],max(0,data.cpu_count),max(0,data.ram_mb),max(0,data.disk_gb),n['id']))
        c.execute('INSERT INTO traffic(node_id,rx_bytes,tx_bytes,at) VALUES(?,?,?,?)',(n['id'],max(0,data.rx_bytes),max(0,data.tx_bytes),time.time()))
        rules=c.execute('SELECT * FROM rules WHERE node_id=? AND enabled=1',(n['id'],)).fetchall()
        return {'ok':True,'node_id':n['id'],'overlay_ip':n['overlay_ip'],'assigned_ports':n['assigned_ports'],'auto_forward':bool(n['auto_forward']),'rules':[dict(r) for r in rules],'gateway_ip':PUBLIC_IP}
@app.get('/api/audit')
def audit_log(authorization:str|None=Header(default=None)):
    auth(authorization,('admin',))
    with db() as c: return {'events':[dict(x) for x in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 200').fetchall()]}



class UserStatusIn(BaseModel):
    user_id:str
    enabled:bool

@app.get('/admin')
def admin_page(): return FileResponse(os.path.join(os.path.dirname(__file__),'..','web','admin.html'))

@app.get('/settings')
def settings_page(): return FileResponse(os.path.join(os.path.dirname(__file__),'..','web','settings.html'))

@app.get('/api/admin/users')
def admin_users(authorization:str|None=Header(default=None)):
    auth(authorization,('admin',))
    with db() as c:
        return {'users':[dict(x) for x in c.execute('SELECT id,username,role,created,enabled FROM users ORDER BY created DESC').fetchall()]}

@app.post('/api/admin/users/status')
def admin_user_status(data:UserStatusIn,authorization:str|None=Header(default=None)):
    u=auth(authorization,('admin',))
    with db() as c:
        target=c.execute('SELECT id,username,role FROM users WHERE id=?',(data.user_id,)).fetchone()
        if not target: raise HTTPException(404,'User not found')
        if target['id']==u['id'] and not data.enabled: raise HTTPException(400,'Cannot disable your own admin account')
        if target['role']=='admin' and not data.enabled and c.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND enabled=1").fetchone()[0]<=1:
            raise HTTPException(400,'Cannot disable the last active administrator')
        c.execute('UPDATE users SET enabled=? WHERE id=?',(int(data.enabled),data.user_id))
        if not data.enabled: c.execute('DELETE FROM sessions WHERE user_id=?',(data.user_id,))
        audit(c,u['username'],'user.status',{'user_id':data.user_id,'enabled':data.enabled})
        return {'ok':True,'enabled':data.enabled}

@app.get('/api/admin/integrations/status')
def integration_status(authorization:str|None=Header(default=None)):
    auth(authorization,('admin',))
    return {'cashfree':{'configured':bool(os.getenv('CASHFREE_CLIENT_ID') and os.getenv('CASHFREE_CLIENT_SECRET')),'mode':os.getenv('CASHFREE_ENV','sandbox')},'crypto':{'configured':bool(os.getenv('NOWPAYMENTS_API_KEY') and os.getenv('NOWPAYMENTS_IPN_SECRET'))},'serververse':{'configured':bool(os.getenv('SERVERVERSE_API_KEY'))},'note':'Readiness only. Provider order creation, signed webhook verification and Serververse provisioning calls are not enabled until implemented and tested.'}

# Customer portal, plans and subscription foundation.
from app.customer_portal import router as customer_router
app.include_router(customer_router)

# Transit IP inventory and provider management (credentials encrypted at rest).
from app.transit_ip import router as transit_ip_router
app.include_router(transit_ip_router)
[exit status 0]