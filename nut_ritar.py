#!/usr/bin/python3
"""Collect metrics and discover UPS devices through local NUT."""
import json
import re
import subprocess
import sys


def snapshot(name):
    result = {"ok": 0, "error": "", "data": {}}
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}", name):
        result["error"] = "Invalid UPS name"
        return result
    try:
        proc = subprocess.run(
            ["/usr/bin/upsc", name + "@127.0.0.1:3493"],
            capture_output=True, text=True, timeout=2, check=False,
        )
        if proc.returncode:
            result["error"] = (proc.stderr.strip() or "upsc failed")[:500]
            return result
        for line in proc.stdout.splitlines():
            key, sep, value = line.partition(": ")
            if sep:
                result["data"][key] = value.strip()
        tokens = result["data"].get("ups.status", "").split()
        if tokens:
            result["data"]["ups.status"] = " ".join(tokens)
        if not tokens or "WAIT" in tokens:
            result["error"] = "NUT status missing or WAIT"
        else:
            result["ok"] = 1
    except (OSError, subprocess.TimeoutExpired, UnicodeError) as exc:
        result["error"] = str(exc)[:500]
    return result


def discover():
    result = {"ok": 0, "error": "", "data": []}
    try:
        proc = subprocess.run(
            ["/usr/bin/upsc", "-l", "127.0.0.1:3493"],
            capture_output=True, text=True, timeout=2, check=False,
        )
        if proc.returncode:
            raise ValueError(proc.stderr.strip() or "upsc list failed")
        names = sorted(set(proc.stdout.splitlines()))
        for name in names:
            if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}", name):
                raise ValueError("Unsupported UPS name: " + name)
        result["data"] = [{"{#UPS.NAME}": name} for name in names]
        result["ok"] = 1
    except (OSError, subprocess.TimeoutExpired, UnicodeError, ValueError) as exc:
        result["error"] = str(exc)[:500]
    return result


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "discover":
        result = discover()
    elif len(sys.argv) == 3 and sys.argv[1] == "snapshot":
        result = snapshot(sys.argv[2])
    else:
        sys.exit("Usage: nut_ritar.py discover | snapshot UPS_NAME")
    print(json.dumps(result))
