"""OpenAI-compatible chat-completions adapter.

Covers LM Studio, Ollama, and Hugging Face Inference Providers, which all
speak the OpenAI /v1/chat/completions dialect. Sippy supplies the tool loop
(file tools scoped to the task workspace) and verifies outputs; the serving
runtime handles Metal/CUDA.
"""
import json
import os
import time
import urllib.error
import urllib.request

from .base import Worker, WorkerRequest, WorkerResult

FILE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write text content to a file inside the task workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Relative path inside the workspace"},
                    "content": {"type": "string", "description": "Full file content"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a text file inside the task workspace.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List files in the task workspace or a subdirectory.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string", "description": "Relative dir, '' for workspace root"}},
                "required": [],
            },
        },
    },
]


def _safe_workspace_path(workspace, rel):
    """Resolve a model-supplied path inside the workspace; reject traversal."""
    rel = (rel or "").strip()
    if not rel:
        raise ValueError("empty path")
    candidate = os.path.normpath(os.path.join(workspace, rel))
    if not candidate.startswith(os.path.abspath(workspace) + os.sep):
        raise ValueError(f"path escapes workspace: {rel}")
    return candidate


class _ToolLoopError(Exception):
    pass


def _post_json(url, payload, headers=None, timeout=120.0):
    data = json.dumps(payload).encode()
    hdrs = {"Content-Type": "application/json", "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def _get_json(url, headers=None, timeout=30.0):
    hdrs = {"Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def discover_models(endpoint, api_key=None, timeout=10.0):
    """List model IDs served at an OpenAI-compatible /v1 endpoint."""
    url = endpoint.rstrip("/") + "/models"
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else None
    data = _get_json(url, headers=headers, timeout=timeout)
    return [m["id"] for m in data.get("data", [])]


class OpenAICompatWorker(Worker):
    kind = "openai"

    def __init__(self, worker_id, name="", endpoint="http://127.0.0.1:1234/v1",
                 model="", api_key=None, est_cost_per_call=0.0, **config):
        super().__init__(worker_id, name=name, endpoint=endpoint, model=model,
                     est_cost_per_call=est_cost_per_call, **config)
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.api_key = api_key or os.environ.get("SIPPY_API_KEY") or \
            os.environ.get("HF_TOKEN")
        self.est_cost_per_call = float(est_cost_per_call or 0)

    def capabilities(self):
        caps = {"chat"}
        if self.model:
            caps.add("model:" + self.model)
        return caps

    def estimate_cost(self, request):
        return self.est_cost_per_call

    def _headers(self):
        if self.api_key:
            return {"Authorization": f"Bearer {self.api_key}"}
        return None

    def run(self, request):
        use_tools = bool(request.meta.get("use_tools")) and bool(request.workspace)
        max_rounds = int(request.meta.get("max_tool_rounds", 8))
        started = time.time()
        messages = []
        if request.system:
            messages.append({"role": "system", "content": request.system})
        messages.append({"role": "user", "content": request.prompt})
        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": request.max_output_tokens,
            "temperature": request.temperature,
            "stream": False,
        }
        if use_tools:
            payload["tools"] = FILE_TOOLS
            payload["tool_choice"] = "auto"

        rounds = 0
        last_error = ""
        while True:
            rounds += 1
            try:
                data = _post_json(self.endpoint + "/chat/completions", payload,
                                  headers=self._headers(),
                                  timeout=request.timeout_s)
            except urllib.error.HTTPError as exc:
                body = ""
                try:
                    body = exc.read().decode()[:500]
                except Exception:
                    pass
                # Some servers reject the tools parameter; fall back to plain chat.
                if use_tools and rounds == 1 and exc.code in (400, 404, 422):
                    use_tools = False
                    payload.pop("tools", None)
                    payload.pop("tool_choice", None)
                    rounds -= 1
                    continue
                last_error = f"HTTP {exc.code}: {body}"
                break
            except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
                break

            latency = round(time.time() - started, 3)
            try:
                choice = data["choices"][0]
                msg = choice["message"]
                finish = choice.get("finish_reason")
            except (KeyError, IndexError, TypeError) as exc:
                return WorkerResult(ok=False, error=f"malformed response: {exc}",
                                    latency_s=latency)

            tool_calls = msg.get("tool_calls")
            if not tool_calls:
                content = msg.get("content") or ""
                usage = data.get("usage") or {}
                return WorkerResult(ok=True, content=content,
                                    cost_usd=self.est_cost_per_call,
                                    usage=usage, latency_s=latency,
                                    meta={"finish_reason": finish,
                                          "model": self.model,
                                          "rounds": rounds,
                                          "used_tools": use_tools})

            if not use_tools or rounds >= max_rounds:
                # Tool calls arrived but we are not looping (or ran out of
                # rounds): surface them as the content so nothing is lost.
                return WorkerResult(
                    ok=False,
                    error=f"tool call after {rounds} round(s) without completion: "
                          + json.dumps(tool_calls)[:500],
                    latency_s=round(time.time() - started, 3))

            messages.append(msg)
            for tc in tool_calls:
                result_text = self._exec_tool(tc, request)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id"),
                    "content": result_text,
                })

        return WorkerResult(ok=False, error=last_error or "no completion",
                            latency_s=round(time.time() - started, 3))

    def _exec_tool(self, tool_call, request):
        """Execute a model-requested file tool, scoped to the workspace."""
        try:
            name = tool_call["function"]["name"]
            args = json.loads(tool_call["function"].get("arguments") or "{}")
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            return f"ERROR: malformed tool call: {exc}"
        ws = request.workspace
        try:
            if name == "write_file":
                path = _safe_workspace_path(ws, args.get("path"))
                os.makedirs(os.path.dirname(path) or ws, exist_ok=True)
                with open(path, "w") as f:
                    f.write(args.get("content", ""))
                return f"wrote {os.path.relpath(path, ws)}"
            if name == "read_file":
                path = _safe_workspace_path(ws, args.get("path"))
                if not os.path.isfile(path):
                    return f"ERROR: no such file: {args.get('path')}"
                with open(path) as f:
                    return f.read()[:20000]
            if name == "list_dir":
                rel = args.get("path") or ""
                path = os.path.join(ws, rel) if rel else ws
                if not os.path.isdir(path):
                    return f"ERROR: no such directory: {rel}"
                entries = sorted(os.listdir(path))
                return ", ".join(entries) if entries else "(empty)"
            return f"ERROR: unknown tool {name!r}"
        except ValueError as exc:
            return f"ERROR: {exc}"
        except OSError as exc:
            return f"ERROR: {type(exc).__name__}: {exc}"