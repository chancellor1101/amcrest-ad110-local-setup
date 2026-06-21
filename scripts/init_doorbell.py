#!/usr/bin/env python3
"""
Initialize an UNINITIALIZED Amcrest AD110 / Dahua VTO via the official Dahua NetSDK.

Why this exists: a fresh/reset AD110 won't accept HTTP/CGI login until initialized, and
Amcrest's ConfigTool build has no Initialize feature (and can't init across subnets). The
NetSDK's CLIENT_InitDevAccountByIP works headlessly *from a host on the same subnet* as the
device's setup AP.

Run on a Linux box on the doorbell's setup-AP subnet. Needs the Dahua NetSDK .so libs (not
included — see README) at $SDK_LIB.

Env: DOORBELL_IP, DOORBELL_LOCAL_IP, DOORBELL_USER(=admin), DOORBELL_PASS, DOORBELL_MAC(optional), SDK_LIB
"""
import ctypes as C, os, sys, time

LIB      = os.environ.get("SDK_LIB", "/opt/dahua-netsdk/lib")
DEV_IP   = os.environ["DOORBELL_IP"].encode()
LOCAL_IP = os.environ.get("DOORBELL_LOCAL_IP", "").encode()
USER     = os.environ.get("DOORBELL_USER", "admin").encode()
PWD      = os.environ["DOORBELL_PASS"].encode()         # 8+ chars, letters+numbers
MAC_HINT = os.environ.get("DOORBELL_MAC", "").encode()

for dep in ["libInfra.so","libNetFramework.so","libStream.so","libStreamSvr.so",
            "libdhconfigsdk.so","libavnetsdk.so"]:
    try: C.CDLL(f"{LIB}/{dep}", mode=C.RTLD_GLOBAL)
    except OSError as e: print("warn load", dep, e)
sdk = C.CDLL(f"{LIB}/libdhnetsdk.so", mode=C.RTLD_GLOBAL)

class NET_IN_INIT(C.Structure):
    _fields_ = [("dwSize",C.c_int),("szMac",C.c_char*40),("szUserName",C.c_char*128),
                ("szPwd",C.c_char*128),("szCellPhone",C.c_char*32),("szMail",C.c_char*64),
                ("byInitStatus",C.c_byte),("byPwdResetWay",C.c_byte),("byReserved",C.c_byte*2)]
class NET_OUT_INIT(C.Structure):
    _fields_ = [("dwSize",C.c_int)]
class DEVICE_IP(C.Structure):
    _fields_ = [("szIP",C.c_char*64)]
class DEVICE_IP_SEARCH_INFO(C.Structure):
    _fields_ = [("dwSize",C.c_int),("nIpNum",C.c_int),("szIPArr",DEVICE_IP*256)]
class DEVICE_NET_INFO_EX(C.Structure):
    _fields_ = [
        ("iIPVersion",C.c_int),("szIP",C.c_char*64),("nPort",C.c_int),
        ("szSubmask",C.c_char*64),("szGateway",C.c_char*64),("szMac",C.c_char*40),
        ("szDeviceType",C.c_char*32),("byManuFactory",C.c_byte),("byDefinition",C.c_byte),
        ("bDhcpEn",C.c_byte),("byReserved1",C.c_byte),("verifyData",C.c_byte*88),
        ("szSerialNo",C.c_char*48),("szDevSoftVersion",C.c_char*128),("szDetailType",C.c_char*32),
        ("szVendor",C.c_char*128),("szDevName",C.c_char*64),("szUserName",C.c_char*16),
        ("szPassWord",C.c_char*16),("nHttpPort",C.c_short),("wVideoInputCh",C.c_short),
        ("wRemoteVideoInputCh",C.c_short),("wVideoOutputCh",C.c_short),("wAlarmInputCh",C.c_short),
        ("wAlarmOutputCh",C.c_short),("bNewWordLen",C.c_int),("szNewPassWord",C.c_char*64),
        ("byInitStatus",C.c_byte),("byPwdResetWay",C.c_byte),("bySpecialAbility",C.c_byte),
        ("szNewDetailType",C.c_char*64),("bNewUserName",C.c_int),("szNewUserName",C.c_char*64),
        ("cReserved",C.c_byte*41)]

sdk.CLIENT_Init.restype = C.c_int
sdk.CLIENT_GetLastError.restype = C.c_uint
sdk.CLIENT_SearchDevicesByIPs.restype = C.c_int
sdk.CLIENT_InitDevAccountByIP.restype = C.c_int

found = {}
CB = C.CFUNCTYPE(None, C.c_void_p, C.c_void_p)
def _cb(pInfo, pUser):
    d = C.cast(pInfo, C.POINTER(DEVICE_NET_INFO_EX)).contents
    found["mac"]=bytes(d.szMac).split(b"\0")[0]
    found["pwdResetWay"]=d.byPwdResetWay & 0xff
    found["initStatus"]=d.byInitStatus & 0xff
    print(f"  [found] {bytes(d.szIP).split(b'0',1)[0].decode(errors='replace')} "
          f"mac={found['mac'].decode()} initStatus=0x{found['initStatus']:02x} "
          f"pwdResetWay=0x{found['pwdResetWay']:02x}  (bit0-1 of initStatus: 1=uninitialized)")
cb = CB(_cb)

print("CLIENT_Init:", sdk.CLIENT_Init(None, None))
si = DEVICE_IP_SEARCH_INFO(); si.dwSize=C.sizeof(DEVICE_IP_SEARCH_INFO); si.nIpNum=1
si.szIPArr[0].szIP = DEV_IP
print(f"Searching {DEV_IP.decode()} ...")
sdk.CLIENT_SearchDevicesByIPs(C.byref(si), cb, None, LOCAL_IP or None, 5000)
time.sleep(1)
if not found:
    print("Device not found by NetSDK search. err=0x%x" % sdk.CLIENT_GetLastError()); sys.exit(2)

inp = NET_IN_INIT(); inp.dwSize=C.sizeof(NET_IN_INIT)
inp.szMac = found.get("mac", MAC_HINT)
inp.szUserName = USER
inp.szPwd = PWD
inp.byPwdResetWay = found.get("pwdResetWay",0) & 0x03   # must match what the search reported
out = NET_OUT_INIT(); out.dwSize=C.sizeof(NET_OUT_INIT)
ok = sdk.CLIENT_InitDevAccountByIP(C.byref(inp), C.byref(out), 5000, LOCAL_IP or None, DEV_IP)
print("InitDevAccountByIP ret:", ok, "err=0x%x" % sdk.CLIENT_GetLastError(),
      "-> SUCCESS" if ok else "-> FAILED")
sdk.CLIENT_Cleanup()
sys.exit(0 if ok else 1)
