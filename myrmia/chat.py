"""Small loopback chat-completions adapter. No caller-controlled workers or tools."""

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import board
from .prompt import PromptError, local_default


def conversation(body):
    if not isinstance(body, dict) or set(body) - {"model", "messages", "stream"}:
        raise ValueError("Supported fields are model, messages and stream=false")
    if body.get("model") != "myrmia" or body.get("stream", False) is not False:
        raise ValueError("Use model myrmia and non-streaming requests")
    turns = body.get("messages")
    if not isinstance(turns, list) or not turns:
        raise ValueError("Provide a list of text messages")
    for turn in turns:
        if (
            not isinstance(turn, dict)
            or set(turn) != {"role", "content"}
            or turn["role"] not in ("user", "assistant", "system", "developer")
            or not isinstance(turn["content"], str)
            or not turn["content"].strip()
        ):
            raise ValueError("Use role and nonempty text content")
    if turns[-1]["role"] != "user":
        raise ValueError("End the conversation with a user message")
    if len(turns) == 1:
        return turns[0]["content"]
    return "Answer the last user message in this conversation.\n" + json.dumps(
        turns, ensure_ascii=False
    )


def server(
    client, *, port=8378, worker=None, allow_cloud=False, max_calls=16, deadline="10m", plan=True
):
    """Expose a single chat worker on loopback. The caller owns the server and client."""
    if max_calls is not None and (type(max_calls) is not int or max_calls < 2):
        raise ValueError("Allow at least two calls for a reviewed response")
    board.limits(dict(max_calls=max_calls, deadline=deadline))
    selected = local_default(client) if worker is None else worker
    row = board.selected_worker(client._controller, dict(worker=selected, allow_cloud=allow_cloud))
    if (
        board.local_worker(row)
        and board.local_endpoint(row["endpoint"]) == f"http://127.0.0.1:{port}/v1"
    ):
        raise ValueError("Choose a chat server port different from the model endpoint")
    model = dict(id="myrmia", object="model", created=0, owned_by="local")

    class ChatHandler(BaseHTTPRequestHandler):
        def send_json(self, status, body):
            data = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def allowed(self):
            if self.headers.get("Origin") is not None or self.headers.get("Host") not in {
                f"{h}:{self.server.server_port}" for h in board.LOCAL
            }:
                self.send_json(403, dict(error=dict(message="Local API clients only")))
                return False
            return True

        def do_GET(self):
            if not self.allowed():
                return
            if self.path == "/v1/models":
                self.send_json(200, dict(object="list", data=[model]))
            else:
                self.send_json(404, dict(error=dict(message="Unknown route")))

        def do_POST(self):
            if not self.allowed():
                return
            if self.path != "/v1/chat/completions":
                return self.send_json(404, dict(error=dict(message="Unknown route")))
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 128000 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Send JSON of up to 128,000 bytes")
                prompt = conversation(json.loads(self.rfile.read(size)))
                answer = client.ask(
                    prompt,
                    worker=selected,
                    format="text",
                    plan=plan,
                    max_calls=max_calls,
                    deadline=deadline,
                    allow_cloud=allow_cloud,
                )
            except (TypeError, ValueError, RecursionError) as exc:
                return self.send_json(400, dict(error=dict(message=str(exc))))
            except PromptError as exc:
                return self.send_json(502, dict(error=dict(message=str(exc), run_id=exc.run_id)))
            except Exception:
                return self.send_json(500, dict(error=dict(message="Chat request failed")))
            self.send_json(
                200,
                dict(
                    id=board.new_id("chatcmpl"),
                    object="chat.completion",
                    created=int(time.time()),
                    model="myrmia",
                    choices=[
                        dict(
                            index=0,
                            message=dict(role="assistant", content=answer),
                            finish_reason="stop",
                        )
                    ],
                ),
            )

    return ThreadingHTTPServer(("127.0.0.1", port), ChatHandler)
