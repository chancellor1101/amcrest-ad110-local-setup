#!/usr/bin/env python3
"""
Attempt to play a G.711a clip out the AD110 speaker via Dahua NetSDK talk/shout.

*** THIS DOES NOT WORK ON THE AD110 *** — kept as a documented dead-end so others don't
re-investigate. Login + SetDeviceMode succeed, but CLIENT_StartTalkEx returns
NET_ERROR_TALK_REJECT (0x80000177): the VTO only accepts audio during an active call-invite
(the cloud/app flow). HTTP /cgi-bin/audio.cgi?action=postAudio also returns 400 on the AD110.
The AD410 supports this; the AD110 does not. Use a separate door speaker (see homeassistant/).

Env: DOORBELL_IP, DOORBELL_USER(=admin), DOORBELL_PASS, SDK_LIB
Usage: python3 announce_test.py clip.alaw [samplerate]
"""
import ctypes as C, os, sys, time

LIB=os.environ.get("SDK_LIB","/opt/dahua-netsdk/lib")
IP=os.environ["DOORBELL_IP"].encode(); USER=os.environ.get("DOORBELL_USER","admin").encode()
PWD=os.environ["DOORBELL_PASS"].encode(); PORT=37777
CLIP=sys.argv[1] if len(sys.argv)>1 else "test.alaw"
SR=int(sys.argv[2]) if len(sys.argv)>2 else 8000

for dep in ["libInfra.so","libNetFramework.so","libStream.so","libStreamSvr.so","libdhconfigsdk.so","libavnetsdk.so"]:
    try: C.CDLL(f"{LIB}/{dep}", mode=C.RTLD_GLOBAL)
    except OSError: pass
sdk=C.CDLL(f"{LIB}/libdhnetsdk.so", mode=C.RTLD_GLOBAL)

class DEVINFO(C.Structure):
    _fields_=[("sSerialNumber",C.c_char*48),("byAlarmInPortNum",C.c_int),("byAlarmOutPortNum",C.c_int),
              ("byDiskNum",C.c_int),("byDVRType",C.c_int),("byChanNum",C.c_int),("byLimitLoginTime",C.c_byte),
              ("byLeftLogTimes",C.c_byte),("bReserved",C.c_byte*2),("byLockLeftTime",C.c_int),("Reserved",C.c_byte*24)]
class TALKDECODE(C.Structure):
    _fields_=[("encodeType",C.c_int),("nAudioBit",C.c_int),("dwSampleRate",C.c_int),("nPacketPeriod",C.c_int),("reserved",C.c_byte*60)]

sdk.CLIENT_Init(None,None)
sdk.CLIENT_LoginEx2.restype=C.c_longlong; sdk.CLIENT_StartTalkEx.restype=C.c_longlong
sdk.CLIENT_TalkSendData.restype=C.c_longlong; sdk.CLIENT_GetLastError.restype=C.c_uint
dev=DEVINFO(); err=C.c_int(0)
lid=sdk.CLIENT_LoginEx2(IP,PORT,USER,PWD,0,None,C.byref(dev),C.byref(err))
print("LoginEx2 lid=%s err=0x%x"%(lid,err.value))
if not lid: sys.exit(1)
ti=TALKDECODE(); ti.encodeType=2; ti.nAudioBit=16; ti.dwSampleRate=SR; ti.nPacketPeriod=25  # 2=G.711a
print("SetDeviceMode(encode):", sdk.CLIENT_SetDeviceMode(C.c_longlong(lid),2,C.byref(ti)))
CB=C.CFUNCTYPE(None,C.c_longlong,C.c_void_p,C.c_int,C.c_byte,C.c_void_p); cb=CB(lambda *a:None)
th=sdk.CLIENT_StartTalkEx(C.c_longlong(lid),cb,None)
print("StartTalkEx th=%s err=0x%x"%(th, sdk.CLIENT_GetLastError()))
if not th:
    print(">>> EXPECTED on AD110: NET_ERROR_TALK_REJECT (0x80000177). Local audio-out is not possible.")
    sdk.CLIENT_Logout(C.c_longlong(lid)); sys.exit(2)
data=open(CLIP,"rb").read(); pkt=int(SR*0.025)
for i in range(0,len(data),pkt):
    chunk=data[i:i+pkt]; buf=(C.c_char*len(chunk)).from_buffer_copy(chunk)
    sdk.CLIENT_TalkSendData(C.c_longlong(th),buf,len(chunk)); time.sleep(0.025)
sdk.CLIENT_StopTalkEx(C.c_longlong(th)); sdk.CLIENT_Logout(C.c_longlong(lid)); sdk.CLIENT_Cleanup()
print("done")
