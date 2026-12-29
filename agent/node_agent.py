#!/usr/bin/env python3
"""Minimal outbound-only node heartbeat agent; it does not execute remote shell commands."""
import os,time,json,urllib.request,socket,platform,shutil
URL=os.environ.get('ZENXCLOUD_CONTROL_URL','').rstrip('/')+'/api/node/heartbeat'; TOKEN=os.environ.get('ZENXCLOUD_TOKEN','')
INTERVAL=int(os.getenv('ZENXCLOUD_INTERVAL','15'))
def stats():
    try:
        raw=open('/proc/net/dev').read().splitlines()[2:]; rx=tx=0
        for line in raw:
            p=line.split()
            if len(p)>=10 and p[0].rstrip(':')!='lo': rx+=int(p[1]); tx+=int(p[9])
        return rx,tx
    except Exception: return 0,0
def inventory():
    try:
        with urllib.request.urlopen('https://api.ipify.org',timeout=4) as r: public_ip=r.read().decode().strip()[:64]
    except Exception: public_ip=''
    try: ram_mb=int(__import__('psutil').virtual_memory().total/1024/1024)
    except Exception:
        try: ram_mb=int(next(x.split()[1] for x in open('/proc/meminfo') if x.startswith('MemTotal:')))//1024
        except Exception: ram_mb=0
    try: disk_gb=int(shutil.disk_usage('/').total/1024**3)
    except Exception: disk_gb=0
    return {'public_ip':public_ip,'os_info':(platform.system()+' '+platform.release())[:160],'cpu_count':os.cpu_count() or 0,'ram_mb':ram_mb,'disk_gb':disk_gb}
def main():
    if not URL.startswith('https://') and '127.0.0.1' not in URL: raise SystemExit('Control URL must use HTTPS')
    if not TOKEN: raise SystemExit('ZENXCLOUD_TOKEN is required')
    while True:
        rx,tx=stats(); body=json.dumps({'hostname':socket.gethostname(),'rx_bytes':rx,'tx_bytes':tx,'listening_ports':[],**inventory()}).encode()
        req=urllib.request.Request(URL,data=body,headers={'Authorization':'Bearer '+TOKEN,'Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(req,timeout=10) as r: print(r.read().decode()[:500],flush=True)
        except Exception as e: print('heartbeat failed:',e,flush=True)
        time.sleep(max(5,INTERVAL))
if __name__=='__main__': main()
[exit status 0]