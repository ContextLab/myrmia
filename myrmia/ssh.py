"""OpenSSH login for the local board. Keep passwords out of files, argv and env."""

import atexit
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

BASE = [
    "/usr/bin/ssh",
    "-oConnectTimeout=8",
    "-oForwardAgent=no",
    "-oPermitLocalCommand=no",
    "-oForwardX11=no",
]
HOST = r"(?:[a-zA-Z0-9_][a-zA-Z0-9_.-]*@)?[a-zA-Z0-9][a-zA-Z0-9_.-]*"
_sessions = {}
_lock = threading.RLock()


def parse(value):
    match = re.fullmatch(
        rf"(?:ssh://)?({HOST})(?::([0-9]{{1,5}}))?(?:/v1)?", value.strip().rstrip("/")
    )
    if not match or (match[2] and not 0 < int(match[2]) <= 65535):
        raise ValueError("Enter username@hostname or an SSH alias. The model port is optional.")
    return match[1], int(match[2]) if match[2] else None


def _config(host):
    result = subprocess.run(["/usr/bin/ssh", "-G", host], capture_output=True, text=True, timeout=5)
    if result.returncode:
        raise ValueError("Check your local OpenSSH configuration.")
    return {
        k: v
        for k, v in (line.split(" ", 1) for line in result.stdout.splitlines() if " " in line)
        if k in ("hostname", "user", "port")
    }


def matching_aliases(host):
    """Consider only literal aliases for this host, and verify the effective login."""
    if "@" not in host:
        return []
    config = Path.home() / ".ssh/config"
    if not config.is_file():
        return []
    name = host.split("@")[1]
    candidates = set()
    for block in re.split(r"(?im)^\s*(?:Host|Match)\s+", config.read_text(errors="replace"))[1:]:
        if re.search(r"(?im)^\s*HostName[\s=]+" + re.escape(name) + r"\s*(?:#.*)?$", block):
            for alias in block.splitlines()[0].split("#")[0].split():
                if alias != name and re.fullmatch(HOST, alias):
                    candidates.add(alias)
    if candidates:
        target = _config(host)
        matches = [alias for alias in candidates if _config(alias) == target]
        return sorted(matches)
    return []


def close_sessions():
    with _lock:
        for proc, folder in _sessions.values():
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            folder.cleanup()
        _sessions.clear()


atexit.register(close_sessions)


def command(host):
    with _lock:
        entry = _sessions.get(host)
        if entry and entry[0].poll() is None:
            path = entry[1].name + "/master"
        else:
            path = "none"
    return BASE + [
        "-oStrictHostKeyChecking=yes",
        "-oBatchMode=yes",
        "-oControlMaster=no",
        "-S",
        path,
    ]


# A private FIFO is read once by OpenSSH's password prompt. The helper contains no secret.
_HELPER = """#!/bin/sh
case "$1" in
    *"password:"*|*"Password:"*) IFS= read -r reply < "$MYRMIA_PIPE"; printf '%s\\n' "$reply" ;;
    *) exit 1 ;;
esac
"""


def password_login(host, password):
    if (
        not isinstance(password, str)
        or not password
        or len(password.encode()) > 1024
        or any(c in password for c in "\r\n\0")
    ):
        raise ValueError("Enter a valid SSH password.")
    with _lock:
        if host in _sessions and _sessions[host][0].poll() is None:
            return
        folder = tempfile.TemporaryDirectory(dir="/tmp")
        pipe, helper, master = [Path(folder.name, n) for n in ("pipe", "ask", "master")]
        proc = None
        try:
            helper.write_text(_HELPER)
            helper.chmod(0o700)
            os.mkfifo(pipe, 0o600)
            env = dict(
                os.environ,
                SSH_ASKPASS=str(helper),
                SSH_ASKPASS_REQUIRE="force",
                MYRMIA_PIPE=str(pipe),
            )
            args = BASE + [
                "-MNT",
                "-oClearAllForwardings=yes",
                "-S",
                str(master),
                "-oStrictHostKeyChecking=yes",
                "-oBatchMode=no",
                "-oControlPersist=no",
                "-oPreferredAuthentications=password",
                "-oNumberOfPasswordPrompts=1",
                host,
            ]
            with open(pipe, "r+b", buffering=0) as stream:
                stream.write(password.encode() + b"\n")
                proc = subprocess.Popen(
                    args,
                    env=env,
                    start_new_session=True,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                until = time.monotonic() + 20
                while proc.poll() is None and time.monotonic() < until:
                    if master.exists():
                        _sessions[host] = (proc, folder)
                        return
                    time.sleep(0.05)
            raise ValueError(
                "SSH login failed. Check your username and password or use an SSH key."
            )
        finally:
            pipe.unlink(missing_ok=True)
            helper.unlink(missing_ok=True)
            if _sessions.get(host, (None,))[0] is not proc or proc is None:
                if proc and proc.poll() is None:
                    proc.terminate()
                    proc.wait()
                folder.cleanup()
