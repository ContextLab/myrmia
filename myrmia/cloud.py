"""Provider-bound credentials. SQLite holds provider and source names only."""

import ctypes
import os
import subprocess
import sys
from dataclasses import dataclass
from urllib.error import HTTPError, URLError

from .workers.openai_compat import _get_json


@dataclass(frozen=True)
class Provider:
    name: str
    endpoint: str
    env: str
    service: str


PROVIDERS = {
    "openai": Provider("OpenAI", "https://api.openai.com/v1", "OPENAI_API_KEY", "openai-api-key"),
    "anthropic": Provider(
        "Anthropic", "https://api.anthropic.com/v1", "ANTHROPIC_API_KEY", "anthropic-api-key"
    ),
    "huggingface": Provider(
        "Hugging Face", "https://router.huggingface.co/v1", "HF_TOKEN", "huggingface-token"
    ),
    "gemini": Provider(
        "Google Gemini",
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "GEMINI_API_KEY",
        "gemini-api-key",
    ),
    "openrouter": Provider(
        "OpenRouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", "openrouter-api-key"
    ),
}
MAC = sys.platform == "darwin"
SOURCES = ("keychain", "existing", "env")


def service(provider, source):
    if source == "existing":
        return PROVIDERS[provider].service
    if source == "keychain":
        return "myrmia." + provider
    raise ValueError("Unknown Keychain source")


def _lookup(provider, source, read=False):
    """Only query fixed service names. Never read secrets for the status display."""
    account = "myrmia"
    if source == "env":
        return os.environ.get(PROVIDERS[provider].env, "").strip()
    if not MAC:
        return ""
    if source == "keychain" and read:
        # Read using the same application identity that created the item.
        security = ctypes.CDLL("/System/Library/Frameworks/Security.framework/Security")
        name = (account + "." + provider).encode()
        length, data = ctypes.c_uint32(), ctypes.c_void_p()
        status = security.SecKeychainFindGenericPassword(
            None,
            len(name),
            name,
            len(account),
            account.encode(),
            ctypes.byref(length),
            ctypes.byref(data),
            None,
        )
        if status:
            return ""
        try:
            return ctypes.string_at(data, length.value).decode(errors="replace").strip()
        finally:
            security.SecKeychainItemFreeContent(None, data)
    command = [
        "/usr/bin/security",
        "find-generic-password",
        "-s",
        account + "." + provider if source == "keychain" else service(provider, source),
    ]
    if source == "keychain":
        command += ["-a", account]
    if read:
        command.append("-w")
    try:
        result = subprocess.run(
            command,
            stdout=subprocess.PIPE if read else subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=30 if read else 3,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if result.returncode:
        return ""
    return result.stdout.decode(errors="replace").strip() if read else "present"


def catalog():
    return [
        {
            "id": pid,
            "name": p.name,
            "endpoint": p.endpoint,
            "env": p.env,
            "service": p.service,
            "mac": MAC,
            "available": [s for s in SOURCES if _lookup(pid, s)],
        }
        for pid, p in PROVIDERS.items()
    ]


def credential(provider, source):
    if provider not in PROVIDERS or source not in SOURCES:
        raise ValueError("Choose a provider and credential source")
    key = _lookup(provider, source, True)
    if not key or not key.isascii() or not key.isprintable():
        raise ValueError(
            f"Cannot access the {PROVIDERS[provider].name} key. Check its source or grant Keychain access."
        )
    return key


def save_key(provider, value, replace=False):
    """Write only Myrmia-owned items via Security.framework, never process arguments."""
    if not MAC:
        raise ValueError("Set the provider environment variable on this platform")
    if provider not in PROVIDERS:
        raise ValueError("Unknown provider")
    value = value.strip()
    if not value or not value.isascii() or not value.isprintable() or len(value) > 8192:
        raise ValueError("Enter a valid single-line API key")
    name = service(provider, "keychain").encode()
    data = value.encode()
    security = ctypes.CDLL("/System/Library/Frameworks/Security.framework/Security")
    args = (None, len(name), name, 6, b"myrmia")
    status = security.SecKeychainAddGenericPassword(*args, len(data), data, None)
    if status == -25299:
        if not replace:
            raise ValueError("A saved Myrmia key exists. Confirm replacement to update it.")
        item = ctypes.c_void_p()
        status = security.SecKeychainFindGenericPassword(*args, None, None, ctypes.byref(item))
        if status == 0:
            try:
                status = security.SecKeychainItemModifyAttributesAndData(
                    item, None, len(data), data
                )
            finally:
                ctypes.CDLL(
                    "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
                ).CFRelease(item)
    if status:
        raise ValueError(f"Keychain could not save this key (status {status})")


def discover(provider, source):
    key = credential(provider, source)
    config = PROVIDERS[provider]
    headers = {"Authorization": f"Bearer {key}"}
    if provider == "anthropic":
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    try:
        data = _get_json(config.endpoint + "/models", headers=headers, timeout=15)
        return sorted(
            {m["id"] for m in data["data"] if isinstance(m.get("id"), str) and key not in m["id"]}
        )
    except HTTPError as exc:
        exc.close()
        raise ValueError(
            f"{config.name} model discovery returned HTTP {exc.code}. Check the key and account permissions."
        ) from None
    except (URLError, OSError, ValueError, TypeError, AttributeError, KeyError):
        raise ValueError(
            f"Could not list models from {config.name}. Enter a chat model ID manually."
        ) from None


def register(store, wid, provider, source, model, tier, enabled=True):
    if provider not in PROVIDERS or source not in SOURCES:
        raise ValueError("Unknown provider or credential source")
    if not _lookup(provider, source):
        raise ValueError("No key found for this source")
    if not model or not model.strip() or not 1 <= tier <= 99:
        raise ValueError("Enter a model ID and tier from 1 to 99")
    p = PROVIDERS[provider]
    with store.atomic():
        if store.get_worker(wid):
            raise ValueError("Worker ID already exists")
        if any(
            w["provider"] == provider and w["model"] == model and w["credential_source"] == source
            for w in store.list_workers()
        ):
            raise ValueError("This model and credential are already registered")
        return store.upsert_worker(
            wid,
            "openai",
            model,
            endpoint=p.endpoint,
            model=model,
            tier=tier,
            enabled=enabled,
            provider=provider,
            credential_source=source,
        )
