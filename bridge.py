#!/usr/bin/env python3
"""Restricted local adapter between ChatGPT/ReMCP and Proton Pass CLI.

Secrets are never printed by this adapter. It exposes metadata-only listing and
password generation inside Proton Pass. Browser autofill remains Proton Pass'
official extension workflow.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

HOME = Path.home()
CLI = shutil.which("pass-cli") or str(HOME / ".local/bin/pass-cli")
SESSION_DIR = HOME / ".local/share/proton-pass-chatgpt-bridge/.session"
SERVICE = "proton-pass-chatgpt-bridge"
ACCOUNT = "agent"
REDACT = re.compile(r"pst_[^\s'\"]+")
SAFE_ITEM_FIELDS = ("title", "id", "item_id", "type", "item_type",
                    "username", "email", "url", "urls", "folder_id",
                    "folder_name", "state")


class BridgeError(RuntimeError):
    pass


def base_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PROTON_PASS_SESSION_DIR"] = str(SESSION_DIR)
    # Persist the CLI's local session key in the active Secret Service keyring.
    env["PROTON_PASS_LINUX_KEYRING"] = "dbus"
    env["PASS_LOG_LEVEL"] = "error"
    env["PATH"] = str(HOME / ".local/bin") + os.pathsep + env.get("PATH", "")
    return env


def secret_token() -> str | None:
    if not shutil.which("secret-tool"):
        raise BridgeError("secret-tool is unavailable; cannot read the local keyring.")
    p = subprocess.run(
        ["secret-tool", "lookup", "service", SERVICE, "account", ACCOUNT],
        text=True, capture_output=True, timeout=10
    )
    token = p.stdout.strip()
    return token if p.returncode == 0 and token else None


def run_cli(args: list[str], *, reason: str | None = None,
            env: dict[str, str] | None = None, input_text: str | None = None,
            timeout: int = 60) -> subprocess.CompletedProcess[str]:
    if not Path(CLI).exists() and not shutil.which(CLI):
        raise BridgeError("Proton Pass CLI is not installed.")
    e = dict(env or base_env())
    if reason:
        if not reason.strip() or len(reason) > 300:
            raise BridgeError("Audit reason must be 1–300 characters.")
        e["PROTON_PASS_AGENT_REASON"] = reason.strip()
    return subprocess.run([CLI, *args], text=True, input=input_text,
                          capture_output=True, env=e, timeout=timeout)


def ensure_agent_session() -> str:
    env = base_env()
    probe = run_cli(["info"], env=env, timeout=20)
    if probe.returncode == 0 and "Personal Access Token" in probe.stdout:
        return probe.stdout

    token = secret_token()
    if not token:
        raise BridgeError(
            "No Proton Pass AI-agent token is stored. Create a scoped AI-agent "
            "token in Proton Pass, then run setup-agent-token.sh locally."
        )

    login_env = dict(env)
    login_env["PROTON_PASS_PERSONAL_ACCESS_TOKEN"] = token
    try:
        login = run_cli(["login"], env=login_env, timeout=45)
    finally:
        token = None
        login_env.pop("PROTON_PASS_PERSONAL_ACCESS_TOKEN", None)

    if login.returncode != 0:
        detail = (login.stderr or login.stdout or "authentication failed").strip()
        detail = REDACT.sub("[redacted]", detail)
        raise BridgeError("Proton Pass agent login failed: " + detail[-500:])

    probe = run_cli(["info"], env=env, timeout=20)
    if probe.returncode != 0 or "Personal Access Token" not in probe.stdout:
        raise BridgeError(
            "CLI did not confirm an agent-token session; refusing to use a full "
            "owner-account session."
        )
    return probe.stdout


def parse_json_output(p: subprocess.CompletedProcess[str]) -> object:
    if p.returncode != 0:
        detail = (p.stderr or p.stdout or "Proton Pass command failed").strip()
        detail = REDACT.sub("[redacted]", detail)
        raise BridgeError(detail[-500:])
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        raise BridgeError("Proton Pass returned an unexpected non-JSON response.")


def safe_vaults(data: object) -> list[dict[str, object]]:
    values = data if isinstance(data, list) else (
        data.get("vaults", []) if isinstance(data, dict) else []
    )
    out = []
    for item in values:
        if isinstance(item, dict):
            row = {}
            for key in ("name", "vault_name", "share_id", "id"):
                if key in item and isinstance(item[key], (str, int)):
                    row[key] = item[key]
            if row:
                out.append(row)
    return out


def safe_items(data: object) -> list[dict[str, object]]:
    values = data if isinstance(data, list) else (
        data.get("items", []) if isinstance(data, dict) else []
    )
    out = []
    for item in values:
        if not isinstance(item, dict):
            continue
        row = {}
        for key in SAFE_ITEM_FIELDS:
            value = item.get(key)
            if isinstance(value, (str, int)):
                row[key] = value
            elif key == "urls" and isinstance(value, list):
                # URLs must be plain strings; never pass through nested objects.
                row[key] = [entry for entry in value if isinstance(entry, str)]
        # Explicitly exclude any field that could contain a secret, regardless
        # of provider schema changes.
        for forbidden in ("password", "secret", "notes", "totp", "fields",
                          "content", "extra_fields", "custom_fields"):
            row.pop(forbidden, None)
        if row:
            out.append(row)
    return out


def cmd_status(_: argparse.Namespace) -> dict[str, object]:
    info = ensure_agent_session()
    lines = [line.strip() for line in info.splitlines() if line.strip()]
    agent_line = next((line for line in lines
                       if "Personal Access Token" in line), "agent session verified")
    return {"ok": True, "connected": True, "identity": agent_line,
            "session_dir": str(SESSION_DIR), "secrets_returned": False}


def cmd_vaults(_: argparse.Namespace) -> dict[str, object]:
    ensure_agent_session()
    p = run_cli(["vault", "list", "--output", "json"])
    return {"ok": True, "vaults": safe_vaults(parse_json_output(p))}


def cmd_items(args: argparse.Namespace) -> dict[str, object]:
    ensure_agent_session()
    cmd = ["item", "list", "--vault-name", args.vault, "--output", "json"]
    if args.type:
        cmd.extend(["--filter-type", args.type])
    p = run_cli(cmd)
    return {"ok": True, "vault": args.vault,
            "items": safe_items(parse_json_output(p)),
            "secrets_returned": False}


def cmd_create_login(args: argparse.Namespace) -> dict[str, object]:
    ensure_agent_session()
    parsed = urlparse(args.url)
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        raise BridgeError("URL must be a valid http or https URL.")
    if not 20 <= args.length <= 64:
        raise BridgeError("Password length must be between 20 and 64.")
    cmd = ["item", "create", "login",
           "--vault-name", args.vault,
           "--title", args.title,
           "--username", args.username,
           "--url", args.url,
           f"--generate-password={args.length},true,true"]
    if args.email:
        cmd.extend(["--email", args.email])
    p = run_cli(cmd, reason=args.reason)
    if p.returncode != 0:
        detail = (p.stderr or p.stdout or "creation failed").strip()
        detail = REDACT.sub("[redacted]", detail)
        raise BridgeError(detail[-500:])
    # Deliberately discard CLI output: never return a generated password.
    return {"ok": True, "created": True, "vault": args.vault,
            "title": args.title, "username": args.username,
            "url": args.url, "password_generated_in_vault": True,
            "password_returned": False}


def cmd_audit(args: argparse.Namespace) -> dict[str, object]:
    ensure_agent_session()
    p = run_cli(["agent", "monitor", "--limit", str(args.limit),
                 "--output", "json"])
    data = parse_json_output(p)
    return {"ok": True, "audit": data}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="proton-pass-bridge",
        description="Restricted Proton Pass adapter for ChatGPT through ReMCP."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Verify scoped agent connection")
    sub.add_parser("vaults", help="List accessible vault metadata")
    items = sub.add_parser("items", help="List login/item metadata only")
    items.add_argument("--vault", required=True)
    items.add_argument("--type", choices=("login", "note", "alias", "credit-card",
                                         "identity", "ssh-key", "wifi", "custom"))
    create = sub.add_parser("create-login",
                            help="Create a login with a password generated inside Proton Pass")
    create.add_argument("--vault", required=True)
    create.add_argument("--title", required=True)
    create.add_argument("--username", required=True)
    create.add_argument("--url", required=True)
    create.add_argument("--email")
    create.add_argument("--length", type=int, default=32)
    create.add_argument("--reason", required=True)
    audit = sub.add_parser("audit", help="Show the Proton agent audit log")
    audit.add_argument("--limit", type=int, default=20)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    handlers = {"status": cmd_status, "vaults": cmd_vaults,
                "items": cmd_items, "create-login": cmd_create_login,
                "audit": cmd_audit}
    try:
        result = handlers[args.command](args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (BridgeError, subprocess.TimeoutExpired, OSError) as exc:
        message = REDACT.sub("[redacted]", str(exc))
        print(json.dumps({"ok": False, "error": message}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
