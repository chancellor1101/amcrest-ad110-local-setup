#!/usr/bin/env python3
"""Generate a raw G.711 A-law clip (8kHz, 8-bit, mono) with no external deps.
Python 3.13 removed `audioop`, so this includes a tiny pure-python A-law encoder.
Usage: python3 make_alaw.py out.alaw   # writes a short 'ding-dong' test tone
"""
import math, sys

def lin2alaw(pcm):  # 16-bit signed -> A-law byte
    mask = 0xD5 if pcm >= 0 else 0x55
    if pcm < 0: pcm = -pcm - 1
    if pcm < 0: pcm = 0
    if pcm > 32635: pcm = 32635
    if pcm >= 256:
        seg = 1; v = pcm >> 8
        while v: seg += 1; v >>= 1
        seg -= 1
        aval = (seg << 4) | ((pcm >> (seg + 3)) & 0x0F)
    else:
        aval = pcm >> 4
    return (aval ^ mask) & 0xFF

def tone(freq, ms, amp=0.55, sr=8000):
    out = bytearray()
    for i in range(int(sr*ms/1000)):
        out.append(lin2alaw(int(amp*32767*math.sin(2*math.pi*freq*i/sr))))
    return out

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "test.alaw"
    buf = tone(660, 500) + tone(523, 600)   # ding-dong
    open(out, "wb").write(bytes(buf))
    print(f"wrote {out}  {len(buf)} bytes (~{len(buf)/8000:.1f}s @8kHz A-law)")
