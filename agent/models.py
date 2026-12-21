"""The language model behind one method, so it can be swapped."""

import json
from dataclasses import dataclass


@dataclass
class Reply:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class DatabricksModel:
    """A chat model served by Databricks, called with the workspace login."""

    def __init__(self, client, endpoint: str):
        self._w, self.name, self._temperature = client, endpoint, True

    def complete(self, system: str, user: str, max_tokens: int = 2000) -> Reply:
        body = {"messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}], "max_tokens": max_tokens}
        path = f"/serving-endpoints/{self.name}/invocations"
        try:
            r = self._w.api_client.do(
                "POST", path, body={**body, "temperature": 0} if self._temperature else body)
        except Exception as error:
            # Some models reject temperature. Remember that and go on without it.
            if not self._temperature or "temperature" not in str(error).lower():
                raise
            self._temperature = False
            r = self._w.api_client.do("POST", path, body=body)
        content = r["choices"][0]["message"].get("content") or ""
        if isinstance(content, list):      # reasoning models return typed parts
            content = "".join(p.get("text", "") for p in content if p.get("type") == "text")
        usage = r.get("usage") or {}
        return Reply(content, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))


# Tried in this order; the first one the workspace lets us call is used.
PREFERRED = [
    "databricks-claude-sonnet-5-5", "databricks-claude-sonnet-4-6", "databricks-gpt-oss-120b",
    "databricks-meta-llama-3-3-70b-instruct", "databricks-llama-4-maverick",
    "databricks-qwen3-next-80b-a3b-instruct", "databricks-gpt-oss-20b",
]


def find_model(client, log=print) -> str:
    served = [e.name for e in client.serving_endpoints.list() if e.task == "llm/v1/chat"]
    log(f"{len(served)} chat models listed: {', '.join(sorted(served)) or 'none'}")
    order = [m for m in PREFERRED if m in served] + sorted(set(served) - set(PREFERRED))
    for name in order:
        try:
            reply = DatabricksModel(client, name).complete("Reply with the word ready.", "Ready?", 300)
            if reply.text.strip():
                log(f"using {name}")
                return name
            log(f"skipped {name}: empty reply")
        except Exception as error:
            log(f"skipped {name}: {str(error)[:160]}")
    raise RuntimeError("no chat model in this workspace could be called")


def parse_json(text: str) -> dict:
    """The first JSON object in a reply, with or without a code fence around it."""
    start = text.find("{")
    if start < 0:
        raise ValueError("the reply contains no JSON object")
    value, _ = json.JSONDecoder().raw_decode(text[start:])
    if not isinstance(value, dict):
        raise ValueError("the reply is not a JSON object")
    return value
