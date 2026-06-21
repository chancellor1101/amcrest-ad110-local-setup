#!/usr/bin/env python3
"""
Join an (already-initialized) Amcrest AD110 to WiFi over its setup AP, via RPC2.

THE KEY GOTCHA: the field that actually matters is `WLan.eth2.Encryption` = "WPA2-PSK-AES"
(a combined auth+cipher value). If you only set Authentication/DataEncryption and leave
Encryption="Off", the radio attempts an UNENCRYPTED join and fails every time, no matter the
passphrase. Per-field CGI setConfig is rejected while eth2 hosts the AP, so we push the whole
eth2 object via RPC configManager.setConfig, then reboot to switch AP->station.

Run on a host on the doorbell's setup-AP subnet.
Env: DOORBELL_IP, DOORBELL_USER(=admin), DOORBELL_PASS, WIFI_SSID, WIFI_PSK
Optional: DOORBELL_ENCRYPTION (default WPA2-PSK-AES; try WPA-PSK-AES / WPA2-PSK-TKIP for older nets)
"""
import socket, json, hashlib, os, sys, time, re

H    = os.environ["DOORBELL_IP"]
USER = os.environ.get("DOORBELL_USER", "admin")
PWD  = os.environ["DOORBELL_PASS"]
SSID = os.environ["WIFI_SSID"]
PSK  = os.environ["WIFI_PSK"]
ENCR = os.environ.get("DOORBELL_ENCRYPTION", "WPA2-PSK-AES")

class RPC:
    def __init__(s): s.sess=None; s.id=0
    def _raw(s,url,payload):
        c=socket.create_connection((H,80),timeout=6); c.settimeout(4)
        b=json.dumps(payload)
        c.sendall(f"POST {url} HTTP/1.1\r\nHost:{H}\r\nContent-Type:application/json\r\nContent-Length:{len(b)}\r\n\r\n{b}".encode())
        data=b""
        try:
            while True:
                ch=c.recv(8192)
                if not ch: break
                data+=ch
                if b"\r\n\r\n" in data:
                    hdr,_,body=data.partition(b"\r\n\r\n")
                    m=re.search(rb"Content-Length:\s*(\d+)",hdr,re.I)
                    if m and len(body)>=int(m.group(1)): break
        except socket.timeout: pass
        c.close()
        try: return json.loads(data.split(b"\r\n\r\n",1)[1].decode())
        except Exception: return {"_dropped":True}   # expected when the radio switches
    def login(s):
        s.id+=1
        ch=s._raw("/RPC2_Login",{"method":"global.login","params":{"userName":USER,"password":"","clientType":"Web3.0","loginType":"Direct"},"id":s.id,"session":""})
        p=ch.get("params",{}); realm,rnd=p.get("realm"),p.get("random"); s.sess=ch.get("session")
        if realm is None: raise SystemExit(f"no challenge (initialized? reachable?): {ch}")
        h1=hashlib.md5(f"{USER}:{realm}:{PWD}".encode("latin-1")).hexdigest().upper()
        ph=hashlib.md5(f"{USER}:{rnd}:{h1}".encode("latin-1")).hexdigest().upper()
        s.id+=1
        r=s._raw("/RPC2_Login",{"method":"global.login","params":{"userName":USER,"password":ph,"clientType":"Web3.0","loginType":"Direct","authorityType":"Default","passwordType":"Default"},"id":s.id,"session":s.sess})
        if not r.get("result"): raise SystemExit(f"login failed (code 268632086 = device not initialized): {r}")
    def call(s,method,params=None):
        s.id+=1
        pl={"method":method,"id":s.id,"session":s.sess}
        if params is not None: pl["params"]=params
        return s._raw("/RPC2",pl)

r=RPC(); r.login(); print("login OK")
cur=r.call("configManager.getConfig",{"name":"WLan"})
eth2=cur.get("params",{}).get("table",{}).get("eth2")
if eth2 is None: raise SystemExit(f"no WLan.eth2 in config: {cur}")
eth2.update({
    "SSID":SSID, "Encryption":ENCR,            # <-- the field that matters
    "Authentication":"WPA/WPA2", "DataEncryption":"AES",
    "KeyType":"Passphrase", "KeyID":0, "KeyFlag":True, "Keys":[PSK,"","",""],
    "Enable":True, "LinkEnable":True, "ConnectEnable":True, "LinkMode":"Auto",
})
eth2.get("Network",{})["DhcpEnable"]=True
out=r.call("configManager.setConfig",{"name":"WLan","table":{"eth2":eth2}})
print("setConfig:", json.dumps(out)[:200], "(_dropped is EXPECTED — radio reconfiguring)")
time.sleep(2)
# reboot to apply the AP->station switch (some firmwares need it; harmless if already switching)
try: r2=RPC(); r2.login(); r2.call("magicBox.reboot"); print("reboot sent")
except SystemExit: print("device already switching to your WiFi (not on AP) — good")
print("\nNow watch your DHCP/AP controller for the doorbell's MAC to appear on your network.")
print("If it doesn't join: your AP may be 5GHz-steered or WPA-strict. The AD110 is 2.4GHz-only;")
print("force the SSID to 2.4GHz, disable band-steering/802.11v, and ensure WPA2-PSK(AES).")
