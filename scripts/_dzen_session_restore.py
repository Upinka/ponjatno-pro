#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Переносит вход в Дзен из Яндекс.Браузера в Chrome.

Cookie там лежат в формате v10: AES-256-GCM, ключ — DPAPI-блок из Local State.
    python scripts/_dzen_session_restore.py list    — проверить расшифровку
    python scripts/_dzen_session_restore.py inject  — записать cookie в Chrome
"""
from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes as wt
import json
import sqlite3
import sys
import time
from pathlib import Path

YB_UD = Path(r"C:\Users\Сашка\AppData\Local\Yandex\YandexBrowser\User Data")
YB_COOKIES = Path(r"F:\ProjectDeepSeek\dzen-portal\logs\_yb\Cookies")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
bcrypt = ctypes.WinDLL("bcrypt", use_last_error=True)


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


class GCM_INFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.ULONG),
        ("dwInfoVersion", wt.ULONG),
        ("pbNonce", ctypes.POINTER(ctypes.c_ubyte)),
        ("cbNonce", wt.ULONG),
        ("pbAuthData", ctypes.POINTER(ctypes.c_ubyte)),
        ("cbAuthData", wt.ULONG),
        ("pbTag", ctypes.POINTER(ctypes.c_ubyte)),
        ("cbTag", wt.ULONG),
        ("pbMacContext", ctypes.POINTER(ctypes.c_ubyte)),
        ("cbMacContext", wt.ULONG),
        ("cbAAD", wt.ULONG),
        ("cbData", ctypes.c_ulonglong),
        ("dwFlags", wt.ULONG),
    ]


def dpapi_unprotect(data: bytes) -> bytes:
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = DATA_BLOB()
    ok = crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None,
                                    0, ctypes.byref(blob_out))
    if not ok:
        raise OSError("CryptUnprotectData: %s" % ctypes.get_last_error())
    out = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    kernel32.LocalFree(blob_out.pbData)
    return out


def master_key() -> bytes:
    state = json.loads((YB_UD / "Local State").read_text(encoding="utf-8"))
    enc = base64.b64decode(state["os_crypt"]["encrypted_key"])
    if not enc.startswith(b"DPAPI"):
        raise SystemExit("ключ не DPAPI — другой формат: %r" % enc[:5])
    return dpapi_unprotect(enc[5:])


def aes_gcm_decrypt(key: bytes, blob: bytes) -> str:
    if not blob.startswith(b"v10"):
        raise SystemExit("неизвестный формат cookie: %r" % blob[:5])
    nonce, payload = blob[3:15], blob[15:]
    cipher, tag = payload[:-16], payload[-16:]

    alg, hkey = wt.HANDLE(), wt.HANDLE()
    bcrypt.BCryptOpenAlgorithmProvider(ctypes.byref(alg), "AES", None, 0)
    mode = "ChainingModeGCM".encode("utf-16-le") + b"\x00\x00"
    bcrypt.BCryptSetProperty(alg, "ChainingMode", mode, len(mode), 0)
    objlen, got = wt.ULONG(), wt.ULONG()
    bcrypt.BCryptGetProperty(alg, "ObjectLength", ctypes.byref(objlen), 4,
                             ctypes.byref(got), 0)
    obj = ctypes.create_string_buffer(objlen.value)
    bcrypt.BCryptGenerateSymmetricKey(alg, ctypes.byref(hkey), obj, objlen.value,
                                      key, len(key), 0)

    info = GCM_INFO()
    info.cbSize = ctypes.sizeof(info)
    info.dwInfoVersion = 1
    nonce_buf = (ctypes.c_ubyte * len(nonce)).from_buffer_copy(nonce)
    tag_buf = (ctypes.c_ubyte * len(tag)).from_buffer_copy(tag)
    info.pbNonce = ctypes.cast(nonce_buf, ctypes.POINTER(ctypes.c_ubyte))
    info.cbNonce = len(nonce)
    info.pbTag = ctypes.cast(tag_buf, ctypes.POINTER(ctypes.c_ubyte))
    info.cbTag = len(tag)
    # без буфера под промежуточный MAC GCM не проверяет тег и отдаёт мусор
    mac_buf = (ctypes.c_ubyte * 16)()
    info.pbMacContext = ctypes.cast(mac_buf, ctypes.POINTER(ctypes.c_ubyte))
    info.cbMacContext = 16

    out = ctypes.create_string_buffer(len(cipher) + 1)
    res = wt.ULONG()
    status = bcrypt.BCryptDecrypt(hkey, cipher, len(cipher), ctypes.byref(info),
                                  None, 0, out, len(cipher), ctypes.byref(res), 0)
    bcrypt.BCryptDestroyKey(hkey)
    bcrypt.BCryptCloseAlgorithmProvider(alg, 0)
    if status != 0:
        raise OSError("BCryptDecrypt: 0x%08X" % (status & 0xFFFFFFFF))
    # Chrome приписывает к значению SHA256(host_key) — 32 байта
    return out.raw[32:res.value].decode("utf-8", "replace")


def cookies() -> list[dict]:
    key = master_key()
    con = sqlite3.connect("file:%s?mode=ro" % YB_COOKIES.as_posix(), uri=True)
    rows = con.execute(
        "select host_key, name, path, is_secure, is_httponly, expires_utc, "
        "encrypted_value, value from cookies where "
        "host_key like '%dzen%' or host_key like '%yandex.ru%' "
        "or host_key like '%yandex.by%' or host_key like '%vk.com%' "
        "or host_key like '%id.vk%'").fetchall()
    out = []
    for host, name, path, secure, http_only, exp, enc, plain in rows:
        if enc:
            value = aes_gcm_decrypt(key, enc)
        else:
            value = plain
        expires = 0
        if exp:
            expires = int(exp / 1000000 - 11644473600)
            if expires < int(time.time()):
                continue
        out.append({"host": host, "name": name, "path": path or "/",
                    "secure": bool(secure), "httpOnly": bool(http_only),
                    "expires": expires, "value": value})
    return out


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    items = cookies()
    print("расшифровано cookie:", len(items))
    for c in items:
        print("  %-22s %-24s len=%d%s" % (c["host"], c["name"], len(c["value"]),
                                          "" if c["expires"] else " (сессия)"))
    if cmd == "list":
        return

    import cdp
    pages = [t for t in cdp.tabs() if t.get("type") == "page" and "dzen.ru" in (t.get("url") or "")]
    if not pages:
        raise SystemExit("нет вкладки Дзена в Chrome")
    t = cdp.Tab(pages[0]["webSocketDebuggerUrl"])
    ok = 0
    for c in items:
        params = {"name": c["name"], "value": c["value"], "path": c["path"],
                  "secure": c["secure"], "httpOnly": c["httpOnly"],
                  "expires": c["expires"]}
        if c["host"].startswith("."):
            params["domain"] = c["host"]
        else:
            params["url"] = "https://%s%s" % (c["host"], c["path"])
        res = t.call("Network.setCookie", **params)
        if (res.get("result") or {}).get("success"):
            ok += 1
        else:
            print("  не принят:", c["host"], c["name"], str(res)[:120])
    print("записано cookie:", ok, "из", len(items))


if __name__ == "__main__":
    main()
