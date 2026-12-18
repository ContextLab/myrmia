"""Translate the shared worker chat and file tools to native Messages requests."""

import json


def request(payload):
    body = {k: payload[k] for k in ("model", "max_tokens")}
    messages = body["messages"] = []
    for item in payload["messages"]:
        role = item["role"]
        if role == "system":
            body["system"] = item["content"]
        elif role == "tool":
            block = {
                "type": "tool_result",
                "tool_use_id": item["tool_call_id"],
                "content": item["content"],
            }
            if messages[-1]["role"] != "user":
                messages.append({"role": "user", "content": []})
            messages[-1]["content"].append(block)
        elif item.get("tool_calls"):
            messages.append(dict(role="assistant", content=item["blocks"]))
        else:
            messages.append(dict(role=role, content=item["content"]))
    if payload.get("tools"):
        body["tools"] = [
            dict(name=f["name"], description=f["description"], input_schema=f["parameters"])
            for f in (tool["function"] for tool in payload["tools"])
        ]
    return body


def response(data):
    blocks = data["content"]
    message = dict(
        role="assistant",
        blocks=blocks,
        content="".join(b["text"] for b in blocks if b["type"] == "text"),
        tool_calls=[
            dict(
                id=b["id"],
                type="function",
                function=dict(name=b["name"], arguments=json.dumps(b["input"])),
            )
            for b in blocks
            if b["type"] == "tool_use"
        ],
    )
    finish = {
        "end_turn": "stop",
        "tool_use": "tool_calls",
        "stop_sequence": "stop",
        "max_tokens": "length",
        "refusal": "content_filter",
        "model_context_window_exceeded": "length",
    }.get(data.get("stop_reason"), "unknown")
    return dict(
        choices=[dict(message=message, finish_reason=finish)],
        usage=data.get("usage", {}),
        model=data.get("model"),
        native_finish=data.get("stop_reason"),
    )
