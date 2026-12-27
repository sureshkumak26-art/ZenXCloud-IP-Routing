#!/usr/bin/env python3
"""Minimal outbound-only node heartbeat agent; it does not execute remote shell commands."""
import os,time,json,urllib.request,socket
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
def main():
    if not URL.startswith('https://') and '127.0.0.1' not in URL: raise SystemExit('Control URL must use HTTPS')
    if not TOKEN: raise SystemExit('ZENXCLOUD_TOKEN is required')
    while True:
        rx,tx=stats(); body=json.dumps({'hostname':socket.gethostname(),'rx_bytes':rx,'tx_bytes':tx,'listening_ports':[]}).encode()
        req=urllib.request.Request(URL,data=body,headers={'Authorization':'Bearer '+TOKEN,'Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(req,timeout=10) as r: print(r.read().decode()[:500],flush=True)
        except Exception as e: print('heartbeat failed:',e,flush=True)
        time.sleep(max(5,INTERVAL))
if __name__=='__main__': main()
