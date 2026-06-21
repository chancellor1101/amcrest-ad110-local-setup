# AD110 deep-dive findings

Notes accumulated while bringing up an AD110 with no app and no cloud. The AD110 is a Dahua VTO
(video door station) OEM, firmware `1.000.00AC00A.0.R` here.

## Ports / protocols
- `80` — HTTP RPC2 (`/RPC2`, `/RPC2_Login`) + CGI (`/cgi-bin/*.cgi`). Works once initialized.
- `554` — RTSP. `/cam/realmonitor?channel=1&subtype=0` (main 1080p), `subtype=1` (sub).
- `37777` — Dahua DVRIP / NetSDK (`CLIENT_LoginEx2`).
- UDP `37810` — DHIP/JSON discovery (`DHDiscover.search`).
- Web UI is effectively dead (all `/js/*` 404), so the browser setup wizard is not an option.

## Init (uninitialized device)
- A fresh/reset device returns RPC2 error **`268632086` = "device not initialised"** to any login.
- **ConfigTool is a dead end:** Amcrest's build (`V3.20.10`, 2018) has *no* Initialize feature,
  and ConfigTool only offers init for devices on the *same subnet* as the tool anyway.
- **What works:** Dahua **NetSDK** `CLIENT_SearchDevicesByIPs` (bind to your local IP) to read the
  device's `byPwdResetWay`, then `CLIENT_InitDevAccountByIP(user=admin, pwd=...)`. Run from a host
  on the doorbell's setup-AP subnet. `initStatus` bits 0-1: `1`=uninitialized, `2`=initialized.
- gen2 login hash (for RPC2): `H1=MD5(user:realm:pass).hexUPPER`; `pass=MD5(user:random:H1).hexUPPER`.

## WiFi join (the big one)
- Interface is `eth2`. The doorbell stages station config while hosting the setup AP; it applies
  on **reboot** (AP -> station).
- **Per-field CGI `setConfig` is rejected** while eth2 hosts the AP. Push the whole `eth2` object
  via **RPC** `configManager.setConfig` instead.
- **The field that matters is `Encryption`**, set to a *combined* value like **`WPA2-PSK-AES`**.
  Leaving `Encryption=Off` (while setting `Authentication`/`DataEncryption`) makes it attempt an
  **unencrypted** association -> fails every time, regardless of correct passphrase. This single
  thing cost ~8 failed attempts.
- Full working `eth2` patch: `SSID`, `Encryption=WPA2-PSK-AES`, `Authentication=WPA/WPA2`,
  `DataEncryption=AES`, `KeyType=Passphrase`, `KeyID=0`, `KeyFlag=true`, `Keys[0]=<passphrase>`,
  `Enable/LinkEnable/ConnectEnable=true`, `Network.DhcpEnable=true`. Then reboot.
- AP-side gotchas (AD110 is **2.4GHz-only**, old radio): force the SSID to **2.4GHz**, and on
  UniFi disable band-steering-by-OUI (`no2ghz_oui`) and 802.11v (`bss_transition`). WPA2-PSK/AES,
  PMF disabled. (TKIP not required — AES works; the failures were the `Encryption` field, not cipher.)

## Lock-down
- On-device: `configManager.setConfig&T2UServer.Enable=false` kills the Amcrest cloud P2P
  (`p2p.amcrestview.com` / `zencamcloud.com`); also `UPnP.Enable=false`.
- Network: a UniFi traffic rule "BLOCK INTERNET" targeting the doorbell MAC blocks WAN while
  leaving local NTP/DNS/Frigate/HA reachable.
- NTP: the device does **not** consume DHCP option 42 — set `NTP.Address` to a local server
  explicitly. DNS via DHCP works (device honors DHCP-provided DNS).

## Two-way / announce audio — NOT possible locally on AD110
Confirmed every path on the device:
- HTTP `/cgi-bin/audio.cgi?action=postAudio` (singlepart/multipart/chunked, G.711A/U) -> **400**.
- NetSDK talk `CLIENT_StartTalkEx` -> **`0x80000177` NET_ERROR_TALK_REJECT**.
- NetSDK shout/announce (`NET_SPEAK_PARAM nMode=1`) -> rejected.
- Setting talk channel / encode mode first -> still rejected.
The speaker is gated behind the cloud/app call-invite flow. The **AD410 supports local two-way;
the AD110 does not.** For "motion -> announce", use a separate speaker driven by HA.

## Recovery
Factory reset (hold button ~10-15s) -> uninitialized setup AP returns -> re-init -> re-join WiFi.
Init is idempotent; this is the safe way out if a WiFi config strands the device.
