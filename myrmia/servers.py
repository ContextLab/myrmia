"""External OpenAI-compatible servers. Keep each SSH forward private to one request."""

import http.client
import json
import re
import socket
import subprocess
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError

from . import ssh
from .workers.openai_compat import _get_json

HF = "hf-endpoint"


def address(provider, value):
    value = value.strip().rstrip("/")
    if provider == HF:
        if not re.fullmatch(
            r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)*\.endpoints\.huggingface\.cloud(?:/v1)?", value
        ):
            raise ValueError("Use an HTTPS URL from *.endpoints.huggingface.cloud")
        return value.removesuffix("/v1") + "/v1"
    if provider == "ssh":
        host, port = ssh.parse(value)
        if not port:
            raise ValueError("Connect to the server to choose its model port automatically.")
        return f"ssh://{host}:{port}/v1"
    raise ValueError("Unknown external server type")


class LoginRequired(ValueError):
    pass


def connect(body, known=()):
    """Resolve a pasted login without storing a password or editing SSH config."""
    host, port = ssh.parse(body["endpoint"])
    provision = body.get("setup") is True
    password = body.pop("password", None)
    if password:
        ssh.password_login(host, password)
    targets = [host]
    if not password:
        aliases = ssh.matching_aliases(host)
        targets = (
            [a for a in aliases if a in known] + [host] + [a for a in aliases if a not in known]
        )
    for candidate in targets:
        try:
            data = _remote(candidate, port, None, "inventory(port, provision, hardware)", provision)
        except LoginRequired:
            continue
        data["endpoint"] = address("ssh", f"{candidate}:{data['port']}")
        data["served"] = [
            dict(model=model, endpoint=address("ssh", f"{candidate}:{number}"))
            for number, models in data.pop("services").items()
            for model in models
        ]
        return data
    return dict(password_required=True)


def host_info(endpoint, model=None):
    host, port = ssh.parse(address("ssh", endpoint))
    action = "setup(port, model)" if model else "dict(hardware(ROOT), **inspect_service(port))"
    return _remote(host, port, model, action, False)


def _remote(host, port, model, action, provision):
    source = "\n".join(
        Path(__file__).with_name(name).read_text() for name in ("hardware.py", "remote_setup.py")
    )
    source += f"""
port, model, provision = {port!r}, {model!r}, {provision!r}
try:
    print(json.dumps({action}))
except Exception as exc:
    print(json.dumps(dict(error=str(exc))))
"""
    try:
        result = subprocess.run(
            ssh.command(host) + ["-oClearAllForwardings=yes", "-T", host, "python3 -"],
            input=source,
            text=True,
            capture_output=True,
            timeout=9000 if model or provision else 40,
        )
    except subprocess.TimeoutExpired:
        raise ValueError("SSH timed out. Check the host and try again.") from None
    if result.returncode or not result.stdout.strip():
        if "Permission denied" in result.stderr:
            raise LoginRequired("Reconnect to the SSH server to sign in.")
        if (
            "Host key verification failed" in result.stderr
            or "HOST IDENTIFICATION HAS CHANGED" in result.stderr
        ):
            raise ValueError(
                "SSH host key unverified or changed. Verify the host fingerprint in OpenSSH first."
            )
        raise ValueError(
            "SSH connection failed. Check hostname, network access and remote Python 3."
        )
    data = json.loads(result.stdout.splitlines()[-1])
    if "error" in data:
        raise ValueError("Remote host: " + data["error"])
    return data


def ssh_json(endpoint, path, payload=None, timeout=20):
    """Use OpenSSH config, known hosts and agent. No remote command or listening TCP port."""
    host, port = address("ssh", endpoint)[6:-3].rsplit(":", 1)
    # A socket pair keeps the write side open until the HTTP response arrives.
    # -W also works with a password-authenticated OpenSSH control connection.
    with _channel(host, port, timeout) as conn:
        try:
            body = json.dumps(payload).encode() if payload else None
            if body:
                from .admission import before_post

                conn.sock.settimeout(before_post(timeout))
            conn.request(
                "POST" if payload else "GET",
                "/api/ps" if path == "api/ps" else "/v1/" + path,
                body=body,
                headers={"Content-Type": "application/json"},
            )
            with conn.getresponse() as resp:
                if resp.status != 200:
                    raise HTTPError(endpoint, resp.status, "Remote model server error", {}, None)
                return json.loads(resp.read(8_000_000))
        except http.client.HTTPException:
            raise OSError("No model response. Check the remote server port.") from None


@contextmanager
def _channel(host, port, timeout):
    client, child = socket.socketpair()
    with client, child:
        proc = subprocess.Popen(
            ssh.command(host) + ["-W", f"127.0.0.1:{port}", host],
            stdin=child,
            stdout=child,
            stderr=subprocess.DEVNULL,
        )
        child.close()
        conn = http.client.HTTPConnection("127.0.0.1", int(port), timeout=timeout)
        client.settimeout(timeout)
        conn.sock = client
        try:
            yield conn
        finally:
            conn.close()
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def key_for(provider, source):
    if provider == HF:
        from .cloud import credential

        return credential("huggingface", source)
    return None


def discover(body):
    provider = body["provider"]
    endpoint = address(provider, body["endpoint"])
    key = key_for(provider, body.get("source"))
    data = (
        ssh_json(endpoint, "models")
        if provider == "ssh"
        else _get_json(endpoint + "/models", {"Authorization": "Bearer " + key}, timeout=15)
    )
    return sorted({row["id"] for row in data["data"] if not key or key not in row["id"]})


def register(store, wid, body):
    provider = body["provider"]
    endpoint = address(provider, body["endpoint"])
    model = body["model"].strip()
    tier = int(body["tier"])
    source = body.get("source") if provider == HF else None
    if not model or not 1 <= tier <= 99:
        raise ValueError("Enter the model ID and tier from 1 to 99")
    if provider == HF:
        from .cloud import SOURCES, _lookup

        if source not in SOURCES or not _lookup("huggingface", source):
            raise ValueError("Choose an available Hugging Face token")
    with store.atomic():
        if any(w["endpoint"] == endpoint and w["model"] == model for w in store.list_workers()):
            raise ValueError("This server and model are already registered")
        return store.upsert_worker(
            wid,
            "openai",
            model,
            endpoint=endpoint,
            model=model,
            tier=tier,
            provider=provider,
            credential_source=source,
        )
