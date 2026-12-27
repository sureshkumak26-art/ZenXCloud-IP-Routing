#!/usr/bin/env python3
"""Reconcile only the dedicated inet zenxcloud nftables table from SQLite."""
import ipaddress, os, sqlite3, subprocess, tempfile
from pathlib import Path

DB=os.getenv("ZENXCLOUD_DB","/var/lib/zenxcloud-routing/state.sqlite3")
PUBLIC=os.getenv("ZENXCLOUD_PUBLIC_IP","")
WAN=os.getenv("ZENXCLOUD_WAN_INTERFACE","")
WG=os.getenv("ZENXCLOUD_WG_INTERFACE","wg0")
TABLE="zenxcloud"
MAX_RULES=4000

def ident(value):
    if not isinstance(value,str) or not value or len(value)>15 or not all(c.isalnum() or c in "_-." for c in value):
        raise ValueError("Invalid interface name")
    return value

def ranges(spec):
    result=[]
    for part in spec.split(","):
        bits=part.strip().split("-")
        if len(bits)>2: raise ValueError("Invalid port range")
        a=int(bits[0]); b=int(bits[-1])
        if not (1<=a<=b<=65535): raise ValueError("Invalid port range")
        result.extend(range(a,b+1))
        if len(result)>MAX_RULES: raise ValueError("Too many ports to reconcile")
    return result

def render():
    public=str(ipaddress.IPv4Address(PUBLIC))
    wan=ident(WAN); wg=ident(WG)
    if subprocess.run(["sysctl","-n","net.ipv4.ip_forward"],capture_output=True,text=True).stdout.strip()!="1":
        raise RuntimeError("IPv4 forwarding is disabled; enable it explicitly after reviewing your network policy")
    con=sqlite3.connect(DB); con.row_factory=sqlite3.Row
    rows=con.execute("""SELECT r.ports,r.proto,r.local_port,n.overlay_ip
        FROM rules r JOIN nodes n ON n.id=r.node_id
        WHERE r.enabled=1 AND n.enabled=1""").fetchall()
    con.close()
    entries=[]
    for row in rows:
        node=str(ipaddress.IPv4Address(row["overlay_ip"]))
        proto=row["proto"]
        if proto not in ("tcp","udp","both"): raise ValueError("Invalid protocol in database")
        ports=ranges(row["ports"])
        for p in ports:
            target=(int(row["local_port"])+p-ports[0]) if row["local_port"] else p
            if not 1<=target<=65535: raise ValueError("Invalid target port")
            for pr in (("tcp","udp") if proto=="both" else (proto,)):
                entries.append((pr,p,node,target))
    if len(entries)>MAX_RULES: raise ValueError("Too many active forwarding entries")
    lines=[
      f"add table inet {TABLE}",
      f"add chain inet {TABLE} prerouting {{ type nat hook prerouting priority dstnat; policy accept; }}",
      f"add chain inet {TABLE} postrouting {{ type nat hook postrouting priority srcnat; policy accept; }}",
      f"add chain inet {TABLE} forward {{ type filter hook forward priority -5; policy accept; }}",
      f'add rule inet {TABLE} forward ct state established,related accept',
    ]
    for proto,port,node,target in entries:
      lines.append(f'add rule inet {TABLE} prerouting iifname != "{wg}" ip daddr {public} {proto} dport {port} dnat to {node}:{target}')
      lines.append(f'add rule inet {TABLE} forward iifname "{wan}" oifname "{wg}" ip daddr {node} {proto} dport {target} accept')
      lines.append(f'add rule inet {TABLE} postrouting oifname "{wg}" ip daddr {node} {proto} dport {target} masquerade')
    return "\n".join(lines)+"\n"

def main():
    if os.getenv("ZENXCLOUD_FIREWALL_ENABLED","false").lower() not in ("1","true","yes"):
        print("Firewall reconciliation is disabled (ZENXCLOUD_FIREWALL_ENABLED=false). No changes made.")
        return
    if not PUBLIC or not WAN:
        raise SystemExit("Set ZENXCLOUD_PUBLIC_IP and ZENXCLOUD_WAN_INTERFACE before enabling reconciliation")
    rules=render()
    exists=subprocess.run(["nft","list","table","inet",TABLE],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
    if exists: rules=f"delete table inet {TABLE}\n"+rules
    with tempfile.NamedTemporaryFile("w",delete=False) as f:
        f.write(rules); path=f.name
    try:
        subprocess.run(["nft","-c","-f",path],check=True)
        subprocess.run(["nft","-f",path],check=True)
    finally:
        Path(path).unlink(missing_ok=True)
    print("ZenXCloud dedicated nftables table reconciled successfully.")
if __name__=="__main__": main()
