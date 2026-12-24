"""Claude does the rubric / rewriting / frame screening in place of Gemini, WITHOUT an API key (D-069).

Two routes, tried in turn:
1. An answer already in the queue `out/claude_llm/<key>/answer.json` — written by an independent Claude session (a
   Claude Code subagent) after reading `request.json`. Key = sha256(model + prompt + schema + image content), so
   changing one word of the script or one pixel of a background means screening again from scratch (rule 2).
2. The `claude -p` command, if installed on the machine and logged in (`claude_bin` or PATH).

If neither route can answer → write `request.json` and raise `ProviderError`: the gate BLOCKS (rule 1). The queue
never makes up an answer itself; the `model_version` recorded in screenings is the model that actually answered (rule 7).
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import shutil
import subprocess
from pathlib import Path

from storyforge.comply.models import ProviderError
from storyforge.core.config import ROOT, LLMCfg

log = logging.getLogger(__name__)

_JSON_TYPES = {
    "object": dict, "array": list, "string": str, "boolean": bool, "integer": int, "number": (int, float),
}


def check_schema(d, schema: dict, route: str = "$") -> None:
    """Minimal check against the subset of JSON Schema the project uses. Wrong → ValueError (the caller turns it into a block)."""
    if d is None and schema.get("nullable"):
        return
    kind = schema.get("type")
    if kind and (not isinstance(d, _JSON_TYPES[kind]) or (isinstance(d, bool) and kind in ("integer", "number"))):
        raise ValueError(f"{route}: expected {kind}, got {type(d).__name__}")
    if "enum" in schema and d not in schema["enum"]:
        raise ValueError(f"{route}: {d!r} not in {schema['enum']}")
    if kind == "object":
        for k in schema.get("required", []):
            if k not in d:
                raise ValueError(f"{route}: missing {k!r}")
        for k, s in schema.get("properties", {}).items():
            if k in d:
                check_schema(d[k], s, f"{route}.{k}")
    elif kind == "array":
        for i, x in enumerate(d):
            check_schema(x, schema.get("items", {}), f"{route}[{i}]")


class ClaudeLLM:
    def __init__(self, cfg: LLMCfg):
        self.cfg = cfg
        self.model = cfg.model
        self.queue_dir = ROOT / cfg.queue_dir
        self.bin = cfg.claude_bin or shutil.which("claude")
        log.info("Claude LLM %s via %s", self.model, self.bin or f"queue {self.queue_dir}")

    def _request_key(self, prompt: str, schema: dict, images: tuple[Path, ...]) -> str:
        h = hashlib.sha256()
        for portion in (self.model, prompt, json.dumps(schema, sort_keys=True, ensure_ascii=False)):
            h.update(portion.encode("utf-8") + b"\0")
        for p in images:
            h.update(hashlib.sha256(p.read_bytes()).digest())
        return h.hexdigest()[:20]

    def generate_json(
        self, prompt: str, schema: dict, temperature: float, images: tuple[Path, ...] = ()
    ) -> tuple[dict, str]:
        d = self.queue_dir / self._request_key(prompt, schema, images)
        answer_path = d / "answer.json"
        if answer_path.exists():
            try:
                a = json.loads(answer_path.read_text(encoding="utf-8"))
                data, model = a["data"], a["model"]
                check_schema(data, schema)
            except (OSError, KeyError, TypeError, ValueError) as e:
                raise ProviderError(f"claude: broken answer at {answer_path}: {e}") from e
            return data, str(model)
        if self.bin:
            data = self._run_cli(prompt, schema, images)
            return data, self.model
        d.mkdir(parents=True, exist_ok=True)
        picture = []
        for i, p in enumerate(images):  # copy: the original file may be overwritten before Claude gets to look
            dest = d / f"image_{i:02d}.png"
            shutil.copyfile(p, dest)
            picture.append(dest.name)
        (d / "request.json").write_text(
            json.dumps({"model": self.model, "prompt": prompt, "schema": schema, "images": picture}, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        raise ProviderError(f"claude: waiting for an answer at {d.relative_to(ROOT) if d.is_relative_to(ROOT) else d}")

    def _run_cli(self, prompt: str, schema: dict, images: tuple[Path, ...]) -> dict:
        content_body = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(p.read_bytes()).decode()}}
            for p in images
        ] + [{"type": "text", "text": prompt}]
        entry = json.dumps({"type": "user", "message": {"role": "user", "content": content_body}}, ensure_ascii=False)
        command = [
            self.bin, "-p", "--model", self.model, "--input-format", "stream-json", "--output-format", "stream-json",
            "--verbose", "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence",
            "--json-schema", json.dumps(schema, ensure_ascii=False),
        ]
        try:
            r = subprocess.run(command, input=entry + "\n", capture_output=True, text=True, timeout=self.cfg.timeout_s, check=False)
            result = next(x for x in map(json.loads, reversed(r.stdout.strip().splitlines())) if x.get("type") == "result")
            if result.get("is_error"):
                raise ValueError(result.get("result"))
            data = result["structured_output"]
            check_schema(data, schema)
        except (OSError, subprocess.SubprocessError, StopIteration, KeyError, ValueError) as e:
            raise ProviderError(f"claude cli {self.model}: {type(e).__name__}: {e}") from e
        return data
