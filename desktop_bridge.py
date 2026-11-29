#!/usr/bin/env python3
"""Safe Proton Pass Free bridge health check.

Does not connect to AT-SPI, enumerate UI controls, inspect browser form fields,
read clipboard contents, read vault data, or retrieve secrets. Website autofill
must be performed by Proton's official browser extension.
"""
import json, os, subprocess, sys

EXTENSION_ID = "ghmbeldphafepmbegfdlkpapadhbakde"
PROFILES = {
    "Brave": os.path.expanduser("~/.config/BraveSoftware/Brave-Browser/Default/Preferences"),
    "Firefox automation": os.path.expanduser("~/.local/share/firefox-bridge/profile-clean/extensions.json"),
}

def running():
    try:
        out = subprocess.check_output(["pgrep", "-af", r"/(proton-pass|Proton Pass)"], text=True)
    except subprocess.CalledProcessError:
        return False
    return any("desktop_bridge.py" not in line for line in out.splitlines())

def extension_status(path, browser):
    if not os.path.isfile(path):
        return {"profile_found": False, "installed": False}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if browser == "Brave":
            ext = data.get("extensions", {}).get("settings", {}).get(EXTENSION_ID)
            return {"profile_found": True, "installed": bool(ext),
                    "enabled": bool(ext and ext.get("state") == 1)}
        addons = data.get("addons", [])
        matches = [a for a in addons if a.get("id") == "protonpass@proton.me"]
        return {"profile_found": True, "installed": bool(matches),
                "enabled": bool(matches and matches[0].get("active"))}
    except Exception as exc:
        return {"profile_found": True, "installed": False, "check_error": type(exc).__name__}

def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd not in ("status", "help", "--help", "-h"):
        print(json.dumps({"ok": False, "error": "Only status/help supported. Use Proton's official extension for autofill."}))
        return 2
    if cmd != "status":
        print("Usage: proton-pass-desktop-bridge [status|help]")
        return 0
    app = running()
    browsers = {name: extension_status(path, name) for name, path in PROFILES.items()}
    result = {
        "ok": app,
        "mode": "desktop-session + official-browser-extension",
        "proton_pass_running": app,
        "browser_extensions": browsers,
        "secrets_read": False,
        "vault_data_read": False,
        "clipboard_read": False,
        "ui_accessibility_tree_read": False,
        "autofill": "Performed only by Proton Pass extension inside the browser"
    }
    print(json.dumps(result, indent=2))
    return 0 if app else 1

if __name__ == "__main__":
    raise SystemExit(main())
