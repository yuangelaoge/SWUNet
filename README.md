<p align="center">
  <img src="Mac版本/icon.png" width="128" height="128" alt="SWUNet Icon" />
</p>

<h1 align="center">SWUNet</h1>

<p align="center">
  <strong>English</strong> &nbsp;|&nbsp; <a href="README_ZH.md">简体中文</a>
</p>

<p align="center">
  <strong>Auto-Login &amp; Multi-Device Anti-Kick Assistant for Southwest University (SWU) Campus Network</strong>
</p>

<p align="center">
  Built for SWU Ruijie ePortal campus Wi-Fi: natively bypasses VPN / Clash TUN interception, supports dual anti-kick modes, one-click session yield, and MAC Authentication Bypass (MAB) management.
</p>

---

## Directory Structure

- `Mac版本/` — Native macOS menu bar app + background daemon + `swunet` CLI (completed, prebuilt Release available)
- `Windows版本/` — Reserved directory (planned)
- `安卓版本/` — Reserved directory (planned)

---

## Core Features (macOS)

1. **Bypass Clash / VPN TUN Hijacking + Auth Server Cross-Check**
   - Binds directly to the physical network interface (Wi-Fi / Ethernet) via macOS `IP_BOUND_IF` and uses direct IP probing/authentication, solving the issue where Clash TUN / FakeIP prevents the captive portal from loading.
   - Cross-checks Ruijie's `getOnlineUserInfo` session endpoint with a strict external HTTP probe to eliminate false-positive "online" states caused by campus DNS/whitelist passthrough.
2. **Dual Operating Modes (Solving the 2-Device Limit)**
   - **Smart Anti-Kick (Default)** — Automatically logs in on boot, wake from sleep, or Wi-Fi switch. If kicked offline by another one of your own devices, it will **not** kick that device back off; instead, it sends a macOS notification so you can reclaim the slot in 1 second when needed.
   - **Always-On Auto-Reconnect** — Monitors connectivity in the background and automatically reconnects on drop (waits out the 10-second cooldown when triggered), ideal for unattended downloads or long-running tasks.
   - **One-Click Yield (Pause + Logout)** — Pauses auto-reconnect and logs out the current session immediately to hand the slot to another device.
3. **Secure & Zero-Dependency**
   - Credentials are stored in **macOS Keychain**, never written in plaintext to scripts or config files.
   - Native SwiftUI/AppKit menu bar & control panel, shipped as a Universal Binary for both **Apple Silicon (M1/M2/M3/M4)** and **Intel Macs**.
4. **MAC Authentication Bypass (MAB) Management**
   - View, bind, and unbind passwordless MAC addresses directly from the GUI or CLI.

---

## Quick Install (Recommended: Download Release)

1. Open the **[Releases](../../releases/latest)** page on the right side of this repository.
2. Download **`SWUNet-v1.0.1-macOS-Universal.dmg`** (or `.zip`).
3. Open the `.dmg` and drag **`SWUNet.app`** into **`Applications`**.
4. Launch `SWUNet.app`:
   - Click **Account Settings** at the bottom and enter your SWU campus network credentials (stored in macOS Keychain).
   - Click **Enable Launch at Login** to activate background monitoring.

> **Blocked by macOS Gatekeeper on first launch?**
> Because this is a free personal open-source utility without paid Apple notarization, run the following command once in Terminal to clear the quarantine flag:
> ```bash
> xattr -cr /Applications/SWUNet.app
> ```

---

## Build from Source (macOS)

```bash
git clone https://github.com/yuangelaoge/SWUNet.git
cd SWUNet/Mac版本
./install.sh
```

This installs both the GUI app (`~/Applications/SWUNet.app`) and the `swunet` CLI:

```bash
swunet status            # Check online status, IP, active devices & MAB list
swunet login             # Log in immediately
swunet yield             # Log out and yield slot (switches to paused mode)
swunet mode smart        # Switch to Mode 1: Smart Anti-Kick
swunet mode keep         # Switch to Mode 2: Always-On Auto-Reconnect
swunet mode pause        # Pause auto-reconnect
swunet mab list          # List bound passwordless MAC addresses
swunet mab bind          # Bind current device MAC
swunet mab unbind <MAC>  # Unbind specified MAC
swunet config --username <USER> --password <PASS>
swunet logs              # View daemon logs
```

Uninstall:
```bash
cd SWUNet/Mac版本
./uninstall.sh
```

---

## Tips

- **Avoid random MAC re-logins**: In macOS **System Settings → Wi-Fi → Campus Wi-Fi Details**, set **Private Wi-Fi Address** to **Off** or **Fixed**.
- **Using 3+ devices**: Campus network enforces a hard limit of 2 simultaneous devices per account. Sharing via a mobile hotspot or router NAT uses only 1 slot for multiple devices.
