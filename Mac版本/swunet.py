#!/usr/bin/env python3
"""SWUNet - Southwest University (SWU) Ruijie ePortal Auto-Login & Slot Manager for macOS.

Features:
- Binds portal & captive-check sockets directly to the physical campus interface (IP_BOUND_IF),
  completely bypassing Clash / VPN TUN routes and FakeIP DNS.
- Mode 1 (smart): Auto-login on wake / Wi-Fi join / startup; NEVER fights back when kicked by
  another device during active use (sends a notification instead so you can reclaim on demand).
- Mode 2 (keep): Always keep this Mac online; auto-reconnect immediately when disconnected.
- Mode pause / yield: Pause auto-reconnect, optionally logging out to yield the slot cleanly.
- MAB (MAC exempt) management: List, bind, and unbind Ruijie MAC-based auto-auth bindings.
"""

import argparse
import ctypes
import http.client
import json
import logging
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

APP_DIR = Path.home() / "Library" / "Application Support" / "SWUNet"
CONFIG_FILE = APP_DIR / "config.json"
STATUS_FILE = APP_DIR / "status.json"
PID_FILE = APP_DIR / "daemon.pid"
LOG_FILE = APP_DIR / "swunet.log"

PORTAL_HOST = "222.198.127.170"
PORTAL_PORT = 80
KEYCHAIN_SERVICE = "com.swunet.campus"
LEGACY_KEYCHAIN_SERVICES = ("com.david.swunet",)
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"

# macOS IP_BOUND_IF socket option (netinet/in.h: #define IP_BOUND_IF 25)
IP_BOUND_IF = 25

# Direct-IP captive portal probes (zero DNS dependency, immune to FakeIP / TUN).
# IMPORTANT: Do NOT include public DNS IPs (e.g. 223.5.5.5) as online probes — campus firewalls
# frequently whitelist DNS servers, causing false-positive "online" reports while unauthenticated!
# Each tuple: (ip, path, host_header, online_checker_fn(status, headers, body))
PROBES = [
    (
        "17.253.144.10",
        "/hotspot-detect.html",
        "captive.apple.com",
        lambda status, headers, body: (
            status == 200
            and "<title>success</title>" in body.lower()
            and "<body>success</body>" in body.lower()
        ),
    ),
    (
        "180.101.50.188",
        "/",
        "www.baidu.com",
        lambda status, headers, body: (
            status in (200, 301, 302)
            and PORTAL_HOST not in body
            and PORTAL_HOST not in headers.get("location", "")
            and (
                "bws" in headers.get("server", "").lower()
                or "baidu.com" in headers.get("location", "").lower()
                or "baidu" in body.lower()
            )
        ),
    ),
    (
        "1.1.1.1",
        "/",
        "1.1.1.1",
        lambda status, headers, body: (
            status in (301, 302)
            and PORTAL_HOST not in body
            and PORTAL_HOST not in headers.get("location", "")
            and "cloudflare" in headers.get("server", "").lower()
            and headers.get("location", "").lower().startswith("https://1.1.1.1")
        ),
    ),
]

# Probes used specifically to elicit Ruijie's captive portal redirect URL when unauthenticated.
# 123.123.123.123 is SWU Ruijie's configured redirectUrl, so try it first.
CAPTIVE_ELICIT_PROBES = [
    ("123.123.123.123", "/", "123.123.123.123"),
    ("180.101.50.188", "/", "www.baidu.com"),
    ("17.253.144.10", "/hotspot-detect.html", "captive.apple.com"),
    ("1.1.1.1", "/", "1.1.1.1"),
]

DEFAULT_CONFIG = {
    "username": "",
    "mode": "smart",  # smart | keep | pause
    "notify": True,
    "poll_interval": 5,
    "keychain_service": KEYCHAIN_SERVICE,
}

logger = logging.getLogger("swunet")


def ensure_app_dir():
    APP_DIR.mkdir(parents=True, exist_ok=True)


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def load_config():
    ensure_app_dir()
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_FILE.exists():
        try:
            loaded = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except Exception as exc:
            logger.warning("Failed to read config.json: %s", exc)
    return cfg


def save_config(cfg):
    ensure_app_dir()
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.chmod(0o600)
    tmp.replace(CONFIG_FILE)


def load_status():
    if STATUS_FILE.exists():
        try:
            return json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_status(payload):
    ensure_app_dir()
    payload = dict(payload)
    payload["checked_at"] = now_iso()
    tmp = STATUS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.chmod(0o600)
    tmp.replace(STATUS_FILE)
    return payload


def get_keychain_password(username, service=KEYCHAIN_SERVICE):
    if not username:
        raise RuntimeError("尚未配置校园网账号，请点击「账号设置」或运行 swunet config 进行配置")
    services = [service] + [s for s in LEGACY_KEYCHAIN_SERVICES if s != service]
    for svc in services:
        res = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-s", svc, "-a", username, "-w"],
            capture_output=True,
            check=False,
        )
        if res.returncode == 0:
            return res.stdout.decode("utf-8").rstrip("\r\n")
    raise RuntimeError(f"钥匙串中未找到账号 {username} 的密码，请点击「账号设置」或运行 swunet config 设置")


def set_keychain_password(username, password, service=KEYCHAIN_SERVICE):
    res = subprocess.run(
        [
            "/usr/bin/security",
            "add-generic-password",
            "-U",
            "-s",
            service,
            "-a",
            username,
            "-w",
            password,
            "-T",
            "/usr/bin/security",
        ],
        capture_output=True,
        check=False,
    )
    if res.returncode != 0:
        err = res.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(f"写入钥匙串失败: {err}")


def send_notification(title, message, subtitle=None):
    def esc(s):
        return s.replace("\\", "\\\\").replace('"', '\\"')

    script = f'display notification "{esc(message)}" with title "{esc(title)}"'
    if subtitle:
        script += f' subtitle "{esc(subtitle)}"'
    try:
        subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, timeout=5, check=False)
    except Exception:
        pass


def signal_daemon(sig=signal.SIGUSR1):
    if not PID_FILE.exists():
        return False
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
        os.kill(pid, sig)
        return True
    except Exception:
        return False


def list_physical_interfaces():
    """Return list of dicts: {iface, ip, mac, is_wifi} for active physical en* interfaces."""
    try:
        out = subprocess.check_output(["/sbin/ifconfig"], text=True, timeout=3)
    except Exception:
        return []

    wifi_iface = None
    try:
        hw = subprocess.check_output(["/usr/sbin/networksetup", "-listallhardwareports"], text=True, timeout=3)
        m = re.search(r"Hardware Port:\s*Wi-Fi\s*\nDevice:\s*(\S+)", hw)
        if m:
            wifi_iface = m.group(1)
    except Exception:
        wifi_iface = "en0"

    ifaces = []
    blocks = re.split(r"(?=^[a-zA-Z0-9]+:\s+flags=)", out, flags=re.M)
    for blk in blocks:
        m_name = re.match(r"^([a-zA-Z0-9]+):\s+flags=\d+<([^>]*)>", blk)
        if not m_name:
            continue
        name, flags = m_name.group(1), m_name.group(2)
        if not name.startswith("en"):
            continue
        if "UP" not in flags or "RUNNING" not in flags:
            continue
        if "status: active" not in blk:
            continue
        m_ip = re.search(r"\binet\s+(\d+\.\d+\.\d+\.\d+)\b", blk)
        if not m_ip:
            continue
        ip = m_ip.group(1)
        if ip.startswith("169.254.") or ip.startswith("127."):
            continue
        m_mac = re.search(r"\bether\s+([0-9a-fA-F:]{17})\b", blk)
        mac = m_mac.group(1).upper() if m_mac else ""
        ifaces.append(
            {
                "iface": name,
                "ip": ip,
                "mac": mac,
                "is_wifi": name == wifi_iface,
            }
        )

    # Prefer campus-looking 10.x / 172.x / 222.198.x interfaces, then Ethernet/Wi-Fi
    def sort_key(item):
        ip = item["ip"]
        campus_like = 0 if (ip.startswith("10.") or ip.startswith("222.198.") or ip.startswith("172.")) else 1
        # Prefer active en0 or ethernet cleanly
        wifi_order = 0 if item["is_wifi"] else 1
        return (campus_like, wifi_order, item["iface"])

    ifaces.sort(key=sort_key)
    return ifaces


class BoundHTTPConnection(http.client.HTTPConnection):
    """HTTPConnection bound directly to a macOS network interface via IP_BOUND_IF."""

    def __init__(self, host, port=80, timeout=4.0, iface=None):
        super().__init__(host, port=port, timeout=timeout)
        self._iface = iface

    def connect(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if self._iface:
            if_idx = socket.if_nametoindex(self._iface)
            sock.setsockopt(socket.IPPROTO_IP, IP_BOUND_IF, if_idx)
        sock.settimeout(self.timeout)
        sock.connect((self.host, self.port))
        self.sock = sock


def bound_http_request(host, path, method="GET", headers=None, body=None, iface=None, timeout=4.0, port=80):
    hdrs = {
        "User-Agent": UA,
        "Cache-Control": "no-cache",
        "Connection": "close",
    }
    if headers:
        hdrs.update(headers)
    if body is not None and "Content-Type" not in hdrs:
        hdrs["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8"
    conn = BoundHTTPConnection(host, port=port, timeout=timeout, iface=iface)
    try:
        conn.request(method, path, body=body, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read(1024 * 1024)
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, resp_headers, raw
    finally:
        try:
            conn.close()
        except Exception:
            pass


def extract_portal_url(status, headers, body_text):
    """Extract SWU ePortal index.jsp URL (with queryString) from HTTP redirect or JS redirect body."""
    candidates = []
    loc = headers.get("location")
    if loc:
        candidates.append(loc)
    candidates.extend(re.findall(r"(?:href|location(?:\.href)?)\s*=\s*['\"]([^'\"]+)['\"]", body_text, re.I))
    candidates.extend(re.findall(r"location\.(?:replace|assign)\(\s*['\"]([^'\"]+)['\"]\s*\)", body_text, re.I))
    candidates.extend(re.findall(r"url\s*=\s*['\"]?(https?://[^'\"\s<>]+)", body_text, re.I))
    candidates.extend(re.findall(r"https?://222\.198\.127\.170(?::\d+)?/eportal/[^\s'\"<>]+", body_text, re.I))

    for cand in candidates:
        cand = cand.replace("&amp;", "&").strip()
        parsed = urllib.parse.urlparse(cand)
        if parsed.hostname == PORTAL_HOST and parsed.path.startswith("/eportal/") and parsed.query:
            return parsed
    return None


def can_reach_portal(iface, timeout=2.0):
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if iface:
            sock.setsockopt(socket.IPPROTO_IP, IP_BOUND_IF, socket.if_nametoindex(iface))
        sock.settimeout(timeout)
        sock.connect((PORTAL_HOST, PORTAL_PORT))
        sock.close()
        return True
    except Exception:
        return False


def pick_campus_interface():
    """Find the active physical interface that can reach SWU's portal server."""
    ifaces = list_physical_interfaces()
    if not ifaces:
        return None, False
    for info in ifaces:
        if can_reach_portal(info["iface"], timeout=1.8):
            return info, True
    # Physical network exists, but SWU portal is unreachable -> off campus
    return ifaces[0], False


def check_portal_auth(iface, local_ip):
    """Query SWU Ruijie ePortal directly to check whether this device IP is authenticated.

    Returns (auth_state, info_dict_or_none):
      auth_state = True  -> portal confirms this IP is logged in (result success/wait + userIndex)
      auth_state = False -> portal explicitly confirms NOT logged in (result fail or empty userIndex)
      auth_state = None  -> portal API unreachable / invalid response (indeterminate)
    """
    info = fetch_online_user_info(iface)
    if info is None:
        return None, None
    result = str(info.get("result") or "").lower()
    user_index = str(info.get("userIndex") or "").strip()
    portal_ip = str(info.get("userIp") or "").strip()
    if result in ("success", "wait") and user_index:
        if not portal_ip or not local_ip or portal_ip == local_ip:
            return True, info
    return False, info


def elicit_portal_redirect(iface, timeout=2.5):
    """Probe non-whitelisted HTTP endpoints over the physical interface to capture Ruijie's redirect URL."""
    for probe_ip, probe_path, host_hdr in CAPTIVE_ELICIT_PROBES:
        try:
            status, headers, raw = bound_http_request(
                probe_ip,
                probe_path,
                method="GET",
                headers={"Host": host_hdr},
                iface=iface,
                timeout=timeout,
            )
            body = raw.decode("utf-8", "replace")
            portal = extract_portal_url(status, headers, body)
            if portal is not None:
                return portal
        except Exception as exc:
            logger.debug("Captive elicit probe %s via %s error: %s", probe_ip, iface, exc)
    return None


def probe_network(iface_info=None, portal_reachable=None):
    """Probe network state directly via the physical campus interface.

    Cross-checks BOTH SWU's ePortal session status (getOnlineUserInfo) AND strict external HTTP
    probes so whitelisted IPs / DNS servers can never cause false-positive "online" reports.

    Returns dict:
      state: 'online' | 'captive' | 'offline_unknown' | 'off_campus' | 'no_network'
      iface: str or None
      local_ip: str or None
      local_mac: str or None
      portal_url: ParseResult or None
      portal_info: dict or None
      detail: str
    """
    if iface_info is None:
        iface_info, portal_reachable = pick_campus_interface()

    if iface_info is None:
        return {
            "state": "no_network",
            "iface": None,
            "local_ip": None,
            "local_mac": None,
            "portal_url": None,
            "portal_info": None,
            "detail": "未连接 Wi-Fi 或有线网络",
        }

    iface = iface_info["iface"]
    base = {
        "iface": iface,
        "local_ip": iface_info["ip"],
        "local_mac": iface_info["mac"],
        "portal_url": None,
        "portal_info": None,
    }

    if not portal_reachable:
        return {
            **base,
            "state": "off_campus",
            "detail": f"当前网络 ({iface} / {iface_info['ip']}) 非西南大学校园网",
        }

    # Step 1: Query SWU Ruijie ePortal directly over en0 (~10-20ms, authoritative ground truth)
    portal_auth, portal_info = check_portal_auth(iface, iface_info["ip"])
    base["portal_info"] = portal_info

    # If the portal explicitly says this device is NOT logged in, NEVER report "online"!
    if portal_auth is False:
        portal = elicit_portal_redirect(iface, timeout=2.5)
        if portal is not None:
            return {
                **base,
                "state": "captive",
                "portal_url": portal,
                "detail": "检测到校园网未认证，需要登录",
            }
        return {
            **base,
            "state": "offline_unknown",
            "detail": "校园网未认证，但暂未捕获到认证跳转页",
        }

    # Step 2: Cross-check actual external connectivity via strict direct-IP HTTP probes
    for probe_ip, probe_path, host_hdr, online_fn in PROBES:
        try:
            status, headers, raw = bound_http_request(
                probe_ip,
                probe_path,
                method="GET",
                headers={"Host": host_hdr},
                iface=iface,
                timeout=2.5,
            )
            body = raw.decode("utf-8", "replace")
            portal = extract_portal_url(status, headers, body)
            if portal is not None:
                return {
                    **base,
                    "state": "captive",
                    "portal_url": portal,
                    "detail": "检测到校园网认证拦截，需要登录",
                }
            if online_fn(status, headers, body):
                return {
                    **base,
                    "state": "online",
                    "detail": "校园网在线，网络畅通",
                }
        except Exception as exc:
            logger.debug("Probe %s via %s error: %s", probe_ip, iface, exc)
            continue

    # All strict external probes failed or timed out — try Ruijie's redirectUrl once to see if captive
    portal = elicit_portal_redirect(iface, timeout=2.0)
    if portal is not None:
        return {
            **base,
            "state": "captive",
            "portal_url": portal,
            "detail": "检测到校园网认证拦截，需要登录",
        }

    return {
        **base,
        "state": "offline_unknown",
        "detail": "在校园网内但外网探测均超时（可能未认证或网关异常）",
    }


def fetch_online_user_info(iface):
    """Query Ruijie ePortal getOnlineUserInfo directly via the campus interface."""
    try:
        _, _, raw = bound_http_request(
            PORTAL_HOST,
            "/eportal/InterFace.do?method=getOnlineUserInfo",
            method="GET",
            iface=iface,
            timeout=3.0,
        )
        data = json.loads(raw.decode("utf-8", "replace"))
        if isinstance(data, dict):
            return data
    except Exception as exc:
        logger.debug("getOnlineUserInfo error: %s", exc)
    return None


def parse_online_summary(online_info):
    """Extract compact, safe summary fields from getOnlineUserInfo."""
    if not online_info or not online_info.get("userIndex"):
        return {}
    online_devices = None
    try:
        balls = json.loads(online_info.get("ballInfo") or "[]")
        for b in balls:
            if b.get("id") == "onlinedevice":
                online_devices = b.get("value")
    except Exception:
        pass

    mab_list = []
    try:
        mabs = json.loads(online_info.get("mabInfo") or "[]")
        for m in mabs:
            mab_list.append(
                {
                    "mac": str(m.get("userMac", "")).upper(),
                    "create_time": m.get("createTime", ""),
                    "device_name": m.get("deviceName", "") or m.get("deviceType", ""),
                }
            )
    except Exception:
        pass

    return {
        "user_index": online_info.get("userIndex"),
        "portal_user": online_info.get("userId") or online_info.get("userName"),
        "portal_ip": online_info.get("userIp"),
        "portal_mac": str(online_info.get("userMac") or "").upper(),
        "package": online_info.get("userPackage"),
        "max_leaving_time": online_info.get("maxLeavingTime"),
        "online_devices": online_devices,
        "has_mab_info": bool(online_info.get("hasMabInfo")),
        "allow_mab": bool(online_info.get("isAlowMab")),
        "mab_max": online_info.get("mabInfoMaxCount"),
        "mab_list": mab_list,
    }


def _build_login_payload(username, password, portal, info, service_value):
    query = urllib.parse.urlencode(sorted(urllib.parse.parse_qsl(portal.query, keep_blank_values=True)))
    encrypted = str(info.get("passwordEncrypt", "false")).lower() == "true"
    pwd_to_send = password
    if encrypted:
        exponent = int(info["publicKeyExponent"], 16)
        modulus = int(info["publicKeyModulus"], 16)
        mac = urllib.parse.parse_qs(portal.query).get("mac", ["111111111"])[0] or "111111111"
        plaintext = int.from_bytes((password + ">" + mac).encode("utf-8"), "big")
        pwd_hex = format(pow(plaintext, exponent, modulus), "x")
        if len(pwd_hex) % 2:
            pwd_hex = "0" + pwd_hex
        pwd_to_send = pwd_hex

    fields = {
        "userId": username,
        "password": pwd_to_send,
        "service": service_value,
        "queryString": query,
        "operatorPwd": "",
        "operatorUserId": "",
        "validcode": "",
        "passwordEncrypt": str(encrypted).lower(),
    }
    return urllib.parse.urlencode(fields).encode("utf-8")


def perform_login(cfg, probe_result=None, retry_preempt=True):
    """Perform Ruijie ePortal login via the physical campus interface.

    Returns (success: bool, message: str, already_online: bool)
    """
    if probe_result is None:
        probe_result = probe_network()

    state = probe_result["state"]
    iface = probe_result["iface"]
    if state == "online":
        return True, "当前已经在线，无需重复登录", True
    if state == "no_network":
        return False, "未连接网络，无法登录", False
    if state == "off_campus":
        return False, "当前不在西南大学校园网内", False

    portal = probe_result.get("portal_url")
    if portal is None:
        return False, "未获取到校园网认证跳转参数（可能尚未拿到 IP 或网络异常）", False

    username = (cfg.get("username") or "").strip()
    if not username:
        return False, "尚未配置校园网账号，请先在控制面板点击「账号设置」", False
    password = get_keychain_password(username, cfg.get("keychain_service", KEYCHAIN_SERVICE))
    query = urllib.parse.urlencode(sorted(urllib.parse.parse_qsl(portal.query, keep_blank_values=True)))

    # Fetch pageInfo first (to check passwordEncrypt and RSA keys)
    _, _, info_raw = bound_http_request(
        PORTAL_HOST,
        "/eportal/InterFace.do?method=pageInfo&" + urllib.parse.urlencode({"queryString": query}),
        method="GET",
        iface=iface,
        timeout=4.0,
    )
    info = {}
    try:
        text = info_raw.decode("utf-8", "replace").strip()
        if text:
            info = json.loads(text)
    except Exception:
        info = {}

    attempts = 3 if retry_preempt else 1
    last_msg = "未知错误"
    for attempt in range(attempts):
        # Try default SWU service value first, fallback to empty string if needed
        for service_val in ("%E9%BB%98%E8%AE%A4", ""):
            payload = _build_login_payload(username, password, portal, info, service_val)
            _, _, resp_raw = bound_http_request(
                PORTAL_HOST,
                "/eportal/InterFace.do?method=login",
                method="POST",
                body=payload,
                iface=iface,
                timeout=6.0,
            )
            resp_text = resp_raw.decode("utf-8", "replace").strip()
            try:
                res = json.loads(resp_text)
            except Exception:
                last_msg = f"认证响应无法解析: {resp_text[:120]}"
                continue

            if str(res.get("result", "")).lower() == "success":
                logger.info("校园网认证成功 (iface=%s, user=%s)", iface, username)
                return True, "校园网登录成功", False

            last_msg = str(res.get("message") or "服务器未返回原因")
            retryable_msg = (
                "10s" in last_msg
                or "抢占" in last_msg
                or "concurrency" in last_msg.lower()
            )
            # If blocked by 10s anti-preempt or transient concurrency control, wait and retry instead of switching service
            if retryable_msg:
                break
            # If clearly password / account error, don't retry alternate service
            if "密码" in last_msg or "账号" in last_msg or "用户不存在" in last_msg:
                return False, f"认证失败：{last_msg}", False

        if (
            "10s" in last_msg
            or "抢占" in last_msg
            or "concurrency" in last_msg.lower()
        ) and attempt + 1 < attempts:
            wait_sec = 5 if ("10s" in last_msg or "抢占" in last_msg) else 3
            logger.info("遇到限流/防抢占限制 (%s)，%d 秒后重试 (%d/%d)...", last_msg, wait_sec, attempt + 1, attempts)
            time.sleep(wait_sec)
            # Refresh captive redirect in case queryString expired
            new_probe = probe_network()
            if new_probe["state"] == "online":
                return True, "校园网已在线", False
            if new_probe.get("portal_url"):
                portal = new_probe["portal_url"]
            continue
        break

    return False, f"认证失败：{last_msg}", False


def perform_logout():
    """Explicitly log out the current device from SWU ePortal."""
    iface_info, reachable = pick_campus_interface()
    if not iface_info or not reachable:
        return False, "当前不在西南大学校园网内，无法下线"
    iface = iface_info["iface"]
    info = fetch_online_user_info(iface)
    user_index = (info or {}).get("userIndex")
    if not user_index:
        return True, "当前设备本就处于未登录状态"

    body = urllib.parse.urlencode({"userIndex": user_index}).encode("utf-8")
    _, _, raw = bound_http_request(
        PORTAL_HOST,
        "/eportal/InterFace.do?method=logout",
        method="POST",
        body=body,
        iface=iface,
        timeout=5.0,
    )
    res = json.loads(raw.decode("utf-8", "replace"))
    if str(res.get("result", "")).lower() == "success":
        return True, "已主动下线，名额已释放给其他设备"
    return False, f"下线失败：{res.get('message', '未知原因')}"


def mab_bind_current():
    iface_info, reachable = pick_campus_interface()
    if not iface_info or not reachable:
        return False, "当前不在西南大学校园网内"
    iface = iface_info["iface"]
    info = fetch_online_user_info(iface)
    user_index = (info or {}).get("userIndex")
    if not user_index:
        return False, "当前未登录校园网，请先登录后再绑定免认证 MAC"

    body = urllib.parse.urlencode({"mac": "", "userIndex": user_index}).encode("utf-8")
    _, _, raw = bound_http_request(
        PORTAL_HOST,
        "/eportal/InterFace.do?method=registerMac",
        method="POST",
        body=body,
        iface=iface,
        timeout=5.0,
    )
    res = json.loads(raw.decode("utf-8", "replace"))
    if str(res.get("result", "")).lower() == "success":
        return True, f"已将本机 MAC ({info.get('userMac', '').upper()}) 注册为无感免认证"
    return False, f"绑定失败：{res.get('message', '未知原因')}"


def mab_unbind(cfg, mac_addr):
    iface_info, reachable = pick_campus_interface()
    if not iface_info or not reachable:
        return False, "当前不在西南大学校园网内"
    iface = iface_info["iface"]
    clean_mac = re.sub(r"[^0-9a-fA-F]", "", mac_addr).upper()
    if len(clean_mac) != 12:
        return False, f"MAC 地址格式不正确: {mac_addr}"

    body = urllib.parse.urlencode({"userId": cfg["username"], "usermac": clean_mac}).encode("utf-8")
    _, _, raw = bound_http_request(
        PORTAL_HOST,
        "/eportal/InterFace.do?method=cancelMacWithUserNameAndMac",
        method="POST",
        body=body,
        iface=iface,
        timeout=5.0,
    )
    res = json.loads(raw.decode("utf-8", "replace"))
    if str(res.get("result", "")).lower() == "success":
        return True, f"已解绑免认证 MAC: {clean_mac}"
    return False, f"解绑失败：{res.get('message', '未知原因')}"


def build_status_snapshot(cfg, probe_res, display_state=None, detail=None, online_summary=None, last_login_at=None, daemon_pid=None):
    prev = load_status()
    summary = online_summary if online_summary is not None else {}
    return {
        "mode": cfg.get("mode", "smart"),
        "username": cfg.get("username", ""),
        "state": display_state or probe_res["state"],
        "raw_state": probe_res["state"],
        "detail": detail or probe_res["detail"],
        "iface": probe_res.get("iface"),
        "local_ip": probe_res.get("local_ip"),
        "local_mac": probe_res.get("local_mac"),
        "portal_mac": summary.get("portal_mac"),
        "online_devices": summary.get("online_devices"),
        "package": summary.get("package"),
        "max_leaving_time": summary.get("max_leaving_time"),
        "has_mab_info": summary.get("has_mab_info"),
        "mab_max": summary.get("mab_max"),
        "mab_list": summary.get("mab_list", prev.get("mab_list", [])),
        "last_login_at": last_login_at or prev.get("last_login_at"),
        "daemon_pid": daemon_pid if daemon_pid is not None else prev.get("daemon_pid"),
    }


def run_daemon():
    ensure_app_dir()
    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")

    wake_requested = {"flag": False}
    check_requested = {"flag": False}
    stop_requested = {"flag": False}

    def handle_usr1(signum, frame):
        check_requested["flag"] = True

    def handle_usr2(signum, frame):
        wake_requested["flag"] = True
        check_requested["flag"] = True

    def handle_term(signum, frame):
        stop_requested["flag"] = True

    signal.signal(signal.SIGUSR1, handle_usr1)
    signal.signal(signal.SIGUSR2, handle_usr2)
    signal.signal(signal.SIGTERM, handle_term)
    signal.signal(signal.SIGINT, handle_term)

    logger.info("SWUNet 守护进程启动 (pid=%d)", os.getpid())

    prev_raw_state = None
    prev_net_sig = None
    last_wall = time.time()
    last_info_fetch = 0.0
    cached_online_summary = {}
    last_login_at = load_status().get("last_login_at")

    # Grace window deadline during which Mode 1 (smart) is allowed to auto-login
    # Start with a 15s startup grace window
    smart_allow_until = time.time() + 15.0
    smart_kicked_notified = False
    keep_next_retry_at = 0.0
    keep_fail_streak = 0

    try:
        while not stop_requested["flag"]:
            cfg = load_config()
            mode = cfg.get("mode", "smart")
            poll_interval = max(2, int(cfg.get("poll_interval", 5)))

            now_wall = time.time()
            wall_gap = now_wall - last_wall
            last_wall = now_wall

            # Detect macOS wake from sleep (either via SIGUSR2 from menu bar or wall-clock jump > 20s)
            event_reason = None
            if wake_requested["flag"] or wall_gap > 20.0:
                wake_requested["flag"] = False
                event_reason = "wake"
                smart_allow_until = now_wall + 25.0
                smart_kicked_notified = False
                keep_next_retry_at = 0.0
                logger.info("检测到系统唤醒 (gap=%.1fs)，开启智能自动登录窗口", wall_gap)

            check_requested["flag"] = False

            probe_res = probe_network()
            raw_state = probe_res["state"]
            net_sig = (probe_res.get("iface"), probe_res.get("local_ip"))

            # Detect joining campus network or IP/interface change
            if raw_state in ("online", "captive", "offline_unknown"):
                if prev_raw_state in (None, "no_network", "off_campus") or (prev_net_sig is not None and net_sig != prev_net_sig):
                    if event_reason is None:
                        event_reason = "network_join"
                    smart_allow_until = max(smart_allow_until, now_wall + 18.0)
                    smart_kicked_notified = False
                    keep_next_retry_at = 0.0
                    logger.info("检测到接入/切换校园网 (%s / %s)，开启自动登录窗口", net_sig[0], net_sig[1])

            display_state = raw_state
            detail = probe_res["detail"]

            if raw_state == "online":
                keep_fail_streak = 0
                keep_next_retry_at = 0.0
                smart_kicked_notified = False
                # Reuse portal_info already fetched by probe_network() when available
                info = probe_res.get("portal_info")
                if info and info.get("userIndex"):
                    cached_online_summary = parse_online_summary(info)
                    last_info_fetch = now_wall
                elif prev_raw_state != "online" or (now_wall - last_info_fetch) >= 30.0:
                    info = fetch_online_user_info(probe_res["iface"])
                    if info and info.get("userIndex"):
                        cached_online_summary = parse_online_summary(info)
                        last_info_fetch = now_wall
                if mode == "pause":
                    detail = "当前在线（已暂停自动重连）"
                elif mode == "smart":
                    detail = "校园网在线（模式一：智能防互挤）"
                else:
                    detail = "校园网在线（模式二：常驻保活）"

            elif raw_state == "captive":
                cached_online_summary = {}
                if mode == "pause":
                    display_state = "paused_captive"
                    detail = "需要登录校园网（当前已暂停自动登录）"

                elif mode == "smart":
                    # Mode 1: Auto-login ONLY during wake / network_join / startup window
                    if now_wall <= smart_allow_until:
                        logger.info("模式一触发自动登录 (reason=%s)", event_reason or "grace_window")
                        ok, msg, _ = perform_login(cfg, probe_res, retry_preempt=True)
                        if ok:
                            last_login_at = now_iso()
                            smart_allow_until = 0.0
                            display_state = "online"
                            detail = "已自动登录校园网（模式一）"
                            info = fetch_online_user_info(probe_res["iface"])
                            if info:
                                cached_online_summary = parse_online_summary(info)
                                last_info_fetch = time.time()
                            if cfg.get("notify", True):
                                send_notification("SWUNet 校园网", "已自动完成校园网登录", subtitle="模式一：智能防互挤")
                            raw_state = "online"
                        else:
                            display_state = "error"
                            detail = msg
                            logger.warning("模式一自动登录失败: %s", msg)
                    else:
                        # Steady state online -> captive means another device kicked this Mac!
                        display_state = "kicked"
                        detail = "已被其他设备挤下线（模式一未抢网，点击「立即登录」可抢回）"
                        if not smart_kicked_notified:
                            smart_kicked_notified = True
                            logger.info("检测到被其他设备挤下线，模式一保持礼让不抢网")
                            if cfg.get("notify", True):
                                send_notification(
                                    "SWUNet 校园网",
                                    "当前已被其他设备挤下线。模式一已避免互挤，需要用 Mac 时请点菜单栏「立即登录」。",
                                    subtitle="模式一：智能防互挤",
                                )

                elif mode == "keep":
                    # Mode 2: Keep online automatically with backoff on repeated errors
                    if now_wall >= keep_next_retry_at:
                        logger.info("模式二检测到掉线，正在自动重连...")
                        ok, msg, _ = perform_login(cfg, probe_res, retry_preempt=True)
                        if ok:
                            last_login_at = now_iso()
                            keep_fail_streak = 0
                            keep_next_retry_at = 0.0
                            display_state = "online"
                            detail = "掉线后已自动重连（模式二）"
                            info = fetch_online_user_info(probe_res["iface"])
                            if info:
                                cached_online_summary = parse_online_summary(info)
                                last_info_fetch = time.time()
                            if cfg.get("notify", True):
                                send_notification("SWUNet 校园网", "检测到掉线，已自动重连上线", subtitle="模式二：常驻保活")
                            raw_state = "online"
                        else:
                            keep_fail_streak += 1
                            backoff = min(30, 5 * keep_fail_streak)
                            keep_next_retry_at = time.time() + backoff
                            display_state = "error"
                            detail = f"{msg}（{backoff}秒后重试）"
                            logger.warning("模式二自动重连失败: %s（%ds后重试）", msg, backoff)
                    else:
                        display_state = "captive"
                        wait_s = max(1, int(keep_next_retry_at - now_wall))
                        detail = f"等待重试自动登录（{wait_s}秒）"

            elif raw_state == "offline_unknown":
                cached_online_summary = {}
                if prev_raw_state != "offline_unknown":
                    logger.warning("校园网状态异常: %s", detail)

            elif raw_state in ("no_network", "off_campus"):
                cached_online_summary = {}
                smart_kicked_notified = False
                keep_fail_streak = 0

            snap = build_status_snapshot(
                cfg,
                probe_res,
                display_state=display_state,
                detail=detail,
                online_summary=cached_online_summary,
                last_login_at=last_login_at,
                daemon_pid=os.getpid(),
            )
            save_status(snap)

            prev_raw_state = raw_state
            prev_net_sig = net_sig

            # Poll faster while settling inside a wake/join window or recovering from offline_unknown
            sleep_sec = 1.5 if (raw_state == "offline_unknown" and (now_wall <= smart_allow_until or mode == "keep")) else poll_interval
            # Interruptible sleep so SIGUSR1 / SIGUSR2 reacts within ~0.2s
            deadline = time.monotonic() + sleep_sec
            while time.monotonic() < deadline:
                if stop_requested["flag"] or check_requested["flag"] or wake_requested["flag"]:
                    break
                time.sleep(0.25)
    finally:
        try:
            if PID_FILE.exists() and PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
                PID_FILE.unlink()
        except Exception:
            pass
        logger.info("SWUNet 守护进程退出")


def format_status_text(snap):
    mode_map = {
        "smart": "模式一：智能防互挤（唤醒/连网自动登，被挤不互顶）",
        "keep": "模式二：常驻自动重连（掉线秒连）",
        "pause": "已暂停（纯手动登录）",
    }
    state_map = {
        "online": "🟢 在线",
        "kicked": "🟠 已被其他设备挤下线（未抢网）",
        "captive": "🟡 需要认证登录",
        "paused_captive": "⏸️  未登录（自动重连已暂停）",
        "offline_unknown": "⚠️  未认证或外网异常",
        "off_campus": "⚪ 非西南大学校园网",
        "no_network": "⚪ 无网络连接",
        "error": "🔴 认证异常",
    }
    lines = [
        f"状态: {state_map.get(snap.get('state'), snap.get('state'))}",
        f"详情: {snap.get('detail', '-')}",
        f"模式: {mode_map.get(snap.get('mode'), snap.get('mode'))}",
        f"账号: {snap.get('username', '-')}",
        f"网卡: {snap.get('iface') or '-'}  |  IP: {snap.get('local_ip') or '-'}  |  本机MAC: {snap.get('local_mac') or '-'}",
    ]
    if snap.get("online_devices") is not None:
        lines.append(
            f"在线设备数: {snap.get('online_devices')}  |  套餐: {snap.get('package') or '-'}  |  剩余时长: {snap.get('max_leaving_time') or '-'}"
        )
    mabs = snap.get("mab_list") or []
    mab_max = snap.get("mab_max")
    if mab_max is not None or mabs:
        lines.append(f"无感免认证 MAC ({len(mabs)}/{mab_max if mab_max is not None else '?'}):")
        if mabs:
            for m in mabs:
                lines.append(f"  - {m['mac']}  (绑定于 {m.get('create_time') or '-'} {m.get('device_name') or ''})")
        else:
            lines.append("  (无)")
    if snap.get("last_login_at"):
        lines.append(f"上次自动/手动登录: {snap.get('last_login_at')}")
    lines.append(f"检查时间: {snap.get('checked_at', '-')}")
    return "\n".join(lines)


def cmd_status(args):
    cfg = load_config()
    if args.cached and STATUS_FILE.exists():
        snap = load_status()
    else:
        probe_res = probe_network()
        online_summary = {}
        if probe_res["state"] == "online" and probe_res["iface"]:
            info = probe_res.get("portal_info") or fetch_online_user_info(probe_res["iface"])
            if info and info.get("userIndex"):
                online_summary = parse_online_summary(info)
        prev = load_status()
        display_state = probe_res["state"]
        detail = probe_res["detail"]
        if probe_res["state"] == "captive" and prev.get("state") == "kicked" and cfg.get("mode") == "smart":
            display_state = "kicked"
            detail = prev.get("detail", detail)
        elif probe_res["state"] == "captive" and cfg.get("mode") == "pause":
            display_state = "paused_captive"
            detail = "需要登录校园网（当前已暂停自动登录）"
        snap = build_status_snapshot(cfg, probe_res, display_state=display_state, detail=detail, online_summary=online_summary)
        snap = save_status(snap)

    if args.json:
        print(json.dumps(snap, ensure_ascii=False, indent=2))
    else:
        print(format_status_text(snap))
    return 0


def cmd_login(args):
    cfg = load_config()
    probe_res = probe_network()
    ok, msg, already = perform_login(cfg, probe_res, retry_preempt=True)
    print(msg)
    if ok:
        info = fetch_online_user_info(probe_res["iface"]) if probe_res.get("iface") else None
        summary = parse_online_summary(info) if info else {}
        snap = build_status_snapshot(
            cfg,
            {**probe_res, "state": "online"},
            display_state="online",
            detail=msg,
            online_summary=summary,
            last_login_at=now_iso() if not already else None,
        )
        save_status(snap)
        signal_daemon(signal.SIGUSR1)
        return 0
    return 1


def cmd_logout(args):
    ok, msg = perform_logout()
    print(msg)
    signal_daemon(signal.SIGUSR1)
    return 0 if ok else 1


def cmd_yield(args):
    cfg = load_config()
    cfg["mode"] = "pause"
    save_config(cfg)
    signal_daemon(signal.SIGUSR1)
    ok, msg = perform_logout()
    print(f"已切换为暂停模式。{msg}")
    signal_daemon(signal.SIGUSR1)
    return 0 if ok else 1


def cmd_mode(args):
    cfg = load_config()
    if not args.target:
        print(cfg.get("mode", "smart"))
        return 0
    cfg["mode"] = args.target
    save_config(cfg)
    signal_daemon(signal.SIGUSR1)
    names = {
        "smart": "模式一：智能防互挤（唤醒/连网自动登，被挤不互顶）",
        "keep": "模式二：常驻自动重连（掉线秒连）",
        "pause": "已暂停（纯手动）",
    }
    print(f"已切换到：{names[args.target]}")
    return 0


def cmd_mab(args):
    cfg = load_config()
    if args.action == "list":
        iface_info, reachable = pick_campus_interface()
        if not iface_info or not reachable:
            print("当前不在西南大学校园网内")
            return 1
        info = fetch_online_user_info(iface_info["iface"])
        summary = parse_online_summary(info)
        if not summary:
            print("当前未登录校园网，无法获取免认证 MAC 列表")
            return 1
        mabs = summary.get("mab_list") or []
        print(f"本机当前认证 MAC: {summary.get('portal_mac') or '-'} (是否已绑定免认证: {'是' if summary.get('has_mab_info') else '否'})")
        print(f"已绑定免认证 MAC ({len(mabs)}/{summary.get('mab_max', '?')}):")
        for m in mabs:
            print(f"  - {m['mac']}  绑定时间: {m.get('create_time') or '-'}  {m.get('device_name') or ''}")
        return 0
    if args.action == "bind":
        ok, msg = mab_bind_current()
        print(msg)
        signal_daemon(signal.SIGUSR1)
        return 0 if ok else 1
    if args.action == "unbind":
        if not args.mac:
            print("请指定要解绑的 MAC 地址，例如: swunet mab unbind AABBCCDDEEFF")
            return 1
        ok, msg = mab_unbind(cfg, args.mac)
        print(msg)
        signal_daemon(signal.SIGUSR1)
        return 0 if ok else 1
    return 1


def cmd_config(args):
    cfg = load_config()
    if args.username:
        cfg["username"] = args.username
    if args.mode:
        cfg["mode"] = args.mode
    if args.notify is not None:
        cfg["notify"] = args.notify == "on"
    if args.poll_interval:
        cfg["poll_interval"] = max(2, args.poll_interval)
    save_config(cfg)
    if args.password:
        set_keychain_password(cfg["username"], args.password, cfg.get("keychain_service", KEYCHAIN_SERVICE))
        print(f"账号 {cfg['username']} 的密码已安全存入 macOS 钥匙串")
    else:
        print("配置已更新")
    signal_daemon(signal.SIGUSR1)
    return 0


def cmd_logs(args):
    if not LOG_FILE.exists():
        print("暂无日志")
        return 0
    lines = LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    for line in lines[-args.lines :]:
        print(line)
    return 0


def setup_logging(is_daemon=False):
    ensure_app_dir()
    handlers = []
    if is_daemon:
        handlers.append(logging.FileHandler(LOG_FILE, encoding="utf-8"))
    else:
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=handlers,
    )


def main():
    parser = argparse.ArgumentParser(prog="swunet", description="西南大学校园网 Mac 自动登录与双模式管理工具")
    sub = parser.add_subparsers(dest="command")

    p_status = sub.add_parser("status", help="查看当前状态")
    p_status.add_argument("--json", action="store_true", help="输出 JSON")
    p_status.add_argument("--cached", action="store_true", help="读取守护进程缓存状态")

    sub.add_parser("login", help="立即登录校园网")
    sub.add_parser("logout", help="主动下线当前设备")
    sub.add_parser("yield", help="暂停自动重连并主动下线（把名额让给其他设备）")

    p_mode = sub.add_parser("mode", help="查看或切换运行模式")
    p_mode.add_argument("target", nargs="?", choices=["smart", "keep", "pause"], help="smart=模式一, keep=模式二, pause=暂停")

    p_mab = sub.add_parser("mab", help="管理无感免认证 MAC")
    p_mab.add_argument("action", choices=["list", "bind", "unbind"])
    p_mab.add_argument("mac", nargs="?", help="要解绑的 MAC 地址")

    p_cfg = sub.add_parser("config", help="配置账号/密码/参数")
    p_cfg.add_argument("--username")
    p_cfg.add_argument("--password")
    p_cfg.add_argument("--mode", choices=["smart", "keep", "pause"])
    p_cfg.add_argument("--notify", choices=["on", "off"])
    p_cfg.add_argument("--poll-interval", type=int)

    p_logs = sub.add_parser("logs", help="查看运行日志")
    p_logs.add_argument("-n", "--lines", type=int, default=30)

    sub.add_parser("daemon", help="运行后台守护进程")

    args = parser.parse_args()
    is_daemon = args.command == "daemon"
    setup_logging(is_daemon=is_daemon)

    if args.command == "daemon":
        run_daemon()
        return 0
    if args.command == "status" or args.command is None:
        if args.command is None:
            args = argparse.Namespace(json=False, cached=False)
        return cmd_status(args)
    if args.command == "login":
        return cmd_login(args)
    if args.command == "logout":
        return cmd_logout(args)
    if args.command == "yield":
        return cmd_yield(args)
    if args.command == "mode":
        return cmd_mode(args)
    if args.command == "mab":
        return cmd_mab(args)
    if args.command == "config":
        return cmd_config(args)
    if args.command == "logs":
        return cmd_logs(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
