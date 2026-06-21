# Amcrest AD110 — fully local setup (no app, no cloud)

Bringing up an **Amcrest AD110** video doorbell **100% locally** — no Amcrest Smart Home app,
no cloud — and integrating it with **Frigate** + **Home Assistant**.

This is the messy-but-complete playbook from getting an *uninitialized* AD110 (the app wouldn't
finish setup) onto a locked-down VLAN with the cloud severed. The AD110 is notoriously painful;
several steps here aren't documented anywhere obvious.

> ⚠️ The AD110 is a **Dahua VTO** OEM. Most of this applies to other Dahua/Amcrest gear, but the
> exact quirks (especially WiFi + audio) are AD110-specific. Use at your own risk — bad config
> can strand the device (recoverable via factory reset + re-init, see below).

## TL;DR of the hard-won findings

1. **Init without the app:** the AD110 won't accept a normal CGI/HTTP login until it's
   *initialized*, and ConfigTool (the usual fallback) **doesn't have an Initialize feature in
   Amcrest's build**, and can't init across subnets anyway. The thing that works is **Dahua's
   official NetSDK** (`CLIENT_InitDevAccountByIP`) driven from a machine **on the same subnet**
   as the doorbell's setup AP. See [`scripts/init_doorbell.py`](scripts/init_doorbell.py).
2. **WiFi join, the #1 gotcha:** set **`WLan.eth2.Encryption = WPA2-PSK-AES`** — the *combined*
   auth+cipher field. Setting `Authentication`/`DataEncryption` while leaving `Encryption=Off`
   makes the radio attempt an **unencrypted** join and it fails *every time*, regardless of
   passphrase. Apply via **RPC** `configManager.setConfig` (per-field CGI writes are rejected
   while `eth2` is hosting the setup AP), then **reboot** to switch AP→station.
   See [`scripts/wifi_join.py`](scripts/wifi_join.py).
3. **Lock-down:** disable the cloud P2P on-device (`T2UServer.Enable=false`) + UPnP, then add a
   firewall/traffic rule blocking the doorbell's WAN access (local NTP/DNS/Frigate/HA stay open).
4. **Two-way / announce audio: NOT possible locally on the AD110.** HTTP `postAudio` → 400; NetSDK
   talk/shout → `NET_ERROR_TALK_REJECT (0x80000177)`. The speaker is gated behind the cloud/app
   call-invite flow. The AD410 supports it; the AD110 does not. Use a separate door speaker.
   See [`docs/FINDINGS.md`](docs/FINDINGS.md).

## What you need

- A Linux box **on the same L2 as the doorbell** for init (its setup AP is open SSID
  `Amcrest DB-<serial>`, gateway `192.168.x.1`, device at `192.168.x.10`-ish).
- **Dahua NetSDK Linux64 `.so` libs** (NOT included — proprietary). Get them from Dahua's
  download center, or the community mirror `github.com/452/dahua-sdk` (`libs/lin64/`). Drop them
  in a folder and point `SDK_LIB` at it. Needed: `libdhnetsdk.so` + `libdhconfigsdk.so` +
  `libavnetsdk.so` + `libNetFramework.so` + `libInfra.so` + `libStream.so` + `libStreamSvr.so`.
- Python 3, `curl`. No `audioop`/ffmpeg needed (pure-python A-law generator included).

## Quick start

```bash
cp scripts/config.example.env .env && $EDITOR .env   # set IP/user/pass/SSID/PSK
set -a; . ./.env; set +a

# 1) Initialize an uninitialized device (run on a host on the doorbell's setup-AP subnet)
SDK_LIB=/path/to/dahua/lib python3 scripts/init_doorbell.py

# 2) Join your WiFi (the Encryption=WPA2-PSK-AES fix), then it reboots onto your network
python3 scripts/wifi_join.py

# 3) (optional) prove the audio-out dead-end for yourself
python3 scripts/make_alaw.py /tmp/test.alaw
SDK_LIB=/path/to/dahua/lib python3 scripts/announce_test.py /tmp/test.alaw   # will FAIL on AD110
```

Then disable phone-home, e.g.:
```bash
curl --digest -u "$DOORBELL_USER:$DOORBELL_PASS" \
  "http://$DOORBELL_IP/cgi-bin/configManager.cgi?action=setConfig&T2UServer.Enable=false"
curl --digest -u "$DOORBELL_USER:$DOORBELL_PASS" \
  "http://$DOORBELL_IP/cgi-bin/configManager.cgi?action=setConfig&UPnP.Enable=false"
```

## Frigate + Home Assistant

- [`frigate/doorbell.yml`](frigate/doorbell.yml) — go2rtc restream (avoids the known "RTSP pull
  kills the chime" issue), main stream for record (with audio), sub for detect.
- [`homeassistant/doorbell.yaml`](homeassistant/doorbell.yaml) — doorbell-press + the
  motion → "announce on a *separate* door speaker" pattern (since the AD110's own speaker is
  cloud-only).

## Recovery if you strand it

Wrong WiFi config can leave it on neither the AP nor your network. **Factory reset** (hold the
button ~10–15s) → it returns to the uninitialized setup AP → re-run `init_doorbell.py` →
`wifi_join.py`. The init method is idempotent and reliable.

## License

MIT — see [LICENSE](LICENSE). Not affiliated with Amcrest or Dahua. NetSDK is © Dahua; not
redistributed here.
