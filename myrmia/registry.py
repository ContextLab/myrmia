"""Live, public model metadata. Only fixed registry origins receive search requests."""

import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
from urllib.request import urlopen

from .workers.openai_compat import _get_json, local_chat_model

HF = "https://huggingface.co/api/models"
REPO = r"[\w.-]+/[\w.-]+"
TAG = r"[a-z0-9][a-z0-9.-]*:[a-zA-Z0-9][\w.-]*"
QUANT = re.compile(r"[-.]((?:I?Q[1-8][A-Z0-9_]*|BF16|F16|MXFP4))(?:-(\d+)-of-(\d+))?\.gguf$", re.I)
POOL = ThreadPoolExecutor(max_workers=6, thread_name_prefix="registry")


def _collect(fetch, targets):
    jobs = [POOL.submit(fetch, target) for target in targets]
    rows, failures = [], 0
    for job in jobs:
        try:
            rows.extend(job.result())
        except (OSError, ValueError, KeyError):
            failures += 1
    if failures and failures == len(jobs):
        raise ValueError("Could not read model sizes from the registry. Try again.")
    return rows, failures


def _chat(name):
    return local_chat_model(name) and not re.search(
        r"rerank|guard|whisper|\bbase\b|\bmlx\b", name, re.I
    )


def _ggufs(repo):
    if not re.fullmatch(REPO, repo, re.ASCII) or ".." in repo or not _chat(repo):
        return []
    data = _get_json(f"{HF}/{repo}?blobs=true", timeout=12)
    if data.get("gated") or data.get("pipeline_tag") not in (
        None,
        "text-generation",
        "image-text-to-text",
    ):
        return []
    groups = {}
    projector = 0
    for row in data.get("siblings", []):
        file = row["rfilename"]
        size = row.get("size") or 0
        if "mmproj" in file.lower():
            projector = max(projector, size)
            continue
        match = QUANT.search(file)
        if not match or re.search(r"\b(mtp|dflash|imatrix|draft)\b", file, re.I):
            continue
        quant, part, count = match.groups()
        groups.setdefault(quant.upper(), []).append((int(part or 1), int(count or 1), size))
    result = []
    for quant, parts in groups.items():
        # LM Studio selects by quantization. Skip ambiguous groups and missing shards.
        if sorted((i, n) for i, n, _ in parts) == [
            (i + 1, len(parts)) for i in range(len(parts))
        ] and all(p[2] > 0 for p in parts):
            result.append((repo + ":" + quant, sum(p[2] for p in parts) + projector))
    return result


def _html(path):
    with urlopen("https://ollama.com/" + path, timeout=10) as response:
        return response.read(6_000_000).decode()


def _tags(family):
    page = _html(f"library/{family}/tags")
    # The library renders mobile and desktop copies of each tag.
    found = {}
    for name, body in re.findall(r'href="/library/(' + TAG + r')"[^>]*>(.*?)</a>', page, re.S):
        size = re.search(r"([\d.]+)\s*(MB|GB|TB)\b", body)
        if not size or not _chat(name) or "cloud" in body.lower():
            continue
        unit = {"MB": 1e6, "GB": 1e9, "TB": 1e12}[size[2]]
        found[name] = int(float(size[1]) * unit)
    return list(found.items())


def search(lm, query):
    words = query.lower().replace(":", " ").split()
    if lm:
        params = urlencode(dict(search=" ".join(words), filter="gguf", sort="downloads", limit=12))
        repos = _get_json(HF + "?" + params, timeout=10)
        return _collect(_ggufs, [r["id"] for r in repos])
    # Ollama's search endpoint can miss entire families on size-only queries.
    # The current library index lists parameter sizes alongside each family.
    sizes = [word for word in words if re.fullmatch(r"\d+(?:\.\d+)?[bm]", word)]
    if not words or words[0] in sizes:
        page = _html("library")
        links = re.findall(r'href="/library/([a-z0-9][a-z0-9.-]*)"[^>]*>(.*?)</a>', page, re.S)
        families = dict.fromkeys(
            family
            for family, card in links
            if all(">" + size + "<" in card.lower() for size in sizes)
        )
    else:
        page = _html("search?" + urlencode({"q": words[0]}))
        families = dict.fromkeys(re.findall(r'href="/library/([a-z0-9][a-z0-9.-]*)"', page))
    targets = [f for f in families if _chat(f)]
    if words and words[0] not in sizes:
        targets = [name for name in targets if words[0] in name]
    if words and words[0] in targets:
        targets.remove(words[0])
        targets.insert(0, words[0])
    rows, failures = _collect(_tags, targets[:10])

    def match(name):
        return all(
            re.search(r"(?<![0-9.])" + re.escape(w) + r"(?![a-z0-9])", name)
            if w in sizes
            else w in name
            for w in words
        )

    return [(name, size) for name, size in rows if match(name.lower())], failures


def verify(lm, model):
    """Resolve a selection again before downloading. Never trust client sizes or URLs."""
    if lm:
        repo, _, quant = model.partition(":")
        if quant:
            for name, size in _ggufs(repo):
                if model == name:
                    return size
    elif re.fullmatch(TAG, model, re.ASCII) and _chat(model) and ".." not in model:
        family, tag = model.split(":")
        manifest = _get_json(
            f"https://registry.ollama.ai/v2/library/{family}/manifests/{tag}", timeout=15
        )
        layers = manifest.get("layers", [])
        if any(
            row["mediaType"] == "application/vnd.ollama.image.model" and row["size"] > 0
            for row in layers
        ):
            return sum(row["size"] for row in layers)
    raise ValueError("Choose a downloadable chat model from the search results.")
