"""AI providers behind one interface. Adding a model = adding one small class to PROVIDERS.

Every provider takes (system prompt, user text, JSON schema) and returns a dict that matches the
schema. The app never depends on a particular vendor: switch on the Upload files page or via
the ruleset's `ai` settings.

    auto               Claude API if ANTHROPIC_API_KEY is set, else the local Claude session, else offline - default
    offline            built-in heuristics (no network)
    claude_session     the Claude Code session signed in on this computer (`claude` command)
    local              Ollama (Llama, Mistral, ...) on your own machine
    anthropic          Claude via the Anthropic API              (ANTHROPIC_API_KEY)
    bedrock            Claude on Amazon Bedrock                  (AWS credentials)
    openai_compatible  any /chat/completions server: Azure OpenAI, vLLM, LM Studio, ...
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import urllib.request
from abc import ABC, abstractmethod

from ... import logs

log = logs.get("ai")


class AIError(RuntimeError):
    pass


class Provider(ABC):
    name = "base"

    def __init__(self, cfg: dict):
        self.cfg = cfg

    @abstractmethod
    def complete_json(self, system: str, user: str, schema: dict) -> dict:
        """Return a dict matching `schema` (plus an optional 'model' key)."""

    def _post(self, url: str, body: dict, headers: dict, timeout: float) -> dict:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except Exception as e:
            raise AIError(f"{self.name} not reachable at {url.split('?')[0]} ({e})") from e


class LocalOllama(Provider):
    """Open-source model on your own hardware via Ollama (https://ollama.com): `ollama run llama3.1`."""
    name = "local"

    def complete_json(self, system, user, schema):
        url = (self.cfg.get("local_url") or "http://localhost:11434").rstrip("/") + "/api/chat"
        model = self.cfg.get("local_model") or "llama3.1:8b"
        data = self._post(url, {"model": model, "stream": False, "format": schema, "options": {"temperature": 0},
                                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
                          {}, float(self.cfg.get("local_timeout") or 90))
        out = json.loads(data["message"]["content"])
        out["model"] = data.get("model", model)
        return out


# Only these environment variables may be sent as an API key - so a settings change can never
# forward another server secret (cloud keys, database passwords) to an outside URL.
ALLOWED_KEY_ENVS = ("AI_API_KEY", "OPENAI_API_KEY", "AZURE_OPENAI_API_KEY")


def key_env_name(name: str | None) -> str:
    name = name or "AI_API_KEY"
    if name not in ALLOWED_KEY_ENVS:
        raise AIError(f"API key variable must be one of {', '.join(ALLOWED_KEY_ENVS)}")
    return name


class OpenAICompatible(Provider):
    """Any server that speaks /chat/completions with JSON-schema output (Azure OpenAI, vLLM, LM Studio...)."""
    name = "openai_compatible"

    def complete_json(self, system, user, schema):
        base = (self.cfg.get("oc_url") or "http://localhost:8001/v1").rstrip("/")
        key = os.environ.get(key_env_name(self.cfg.get("oc_key_env")), "")
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        if self.cfg.get("oc_azure"):
            headers = {"api-key": key}
        data = self._post(f"{base}/chat/completions", {
            "model": self.cfg.get("oc_model") or "default", "temperature": 0,
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema, "strict": True}},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
            headers, float(self.cfg.get("oc_timeout") or 90))
        out = json.loads(data["choices"][0]["message"]["content"])
        out["model"] = data.get("model", self.cfg.get("oc_model"))
        return out


class Claude(Provider):
    """Claude through the Anthropic SDK (Anthropic API, or Amazon Bedrock with name='bedrock')."""
    name = "anthropic"

    def complete_json(self, system, user, schema):
        import anthropic
        bedrock = self.name == "bedrock"
        if bedrock:
            client = anthropic.AnthropicBedrockMantle(aws_region=self.cfg.get("bedrock_region") or os.environ.get("AWS_REGION", "us-east-1"))
        else:
            client = anthropic.Anthropic()
        model = self.cfg.get("model") or "claude-opus-5-5"
        kwargs = dict(model=("anthropic." + model) if bedrock and not model.startswith("anthropic.") else model, max_tokens=4000, system=system,
                      output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
                      messages=[{"role": "user", "content": user}])
        try:
            if bedrock:
                resp = client.messages.create(**kwargs)
            else:
                resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        except anthropic.RateLimitError as e:
            raise AIError(f"AI rate limited; try again shortly ({e.message})") from e
        except anthropic.APIStatusError as e:
            raise AIError(f"AI request failed ({e.status_code}): {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise AIError("AI service unreachable - check network / credentials") from e
        if resp.stop_reason == "refusal":
            raise AIError("AI declined to answer this case")
        out = json.loads(next((b.text for b in resp.content if b.type == "text"), "{}"))
        out["model"] = resp.model
        return out


class ClaudeBedrock(Claude):
    name = "bedrock"


class ClaudeSession(Provider):
    """The Claude Code session already signed in on this computer - no API key needed.

    Runs `claude -p` headless with no tools, no MCP servers and a short system prompt of our own,
    in an empty folder, so only this item's evidence is sent (a few cents per question).
    """
    name = "claude_session"

    def complete_json(self, system, user, schema):
        exe = shutil.which("claude")
        if not exe:
            raise AIError("Claude session not available - the 'claude' command is not installed on this server")
        model = self.cfg.get("session_model") or "sonnet"
        cmd = [exe, "-p", user, "--output-format", "json", "--json-schema", json.dumps(schema), "--system-prompt", system,
               "--tools", "", "--strict-mcp-config", "--no-session-persistence", "--model", model]
        with tempfile.TemporaryDirectory(prefix="recon-ai-") as cwd:  # empty folder: no project files or instructions picked up
            try:
                r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                   timeout=float(self.cfg.get("session_timeout") or 120))
            except subprocess.TimeoutExpired as e:
                raise AIError("Claude session timed out") from e
        try:
            data = json.loads(r.stdout)
        except json.JSONDecodeError as e:
            raise AIError(f"Claude session failed: {(r.stderr or r.stdout).strip()[:200] or 'no output'} (is it signed in? run 'claude' once)") from e
        if data.get("is_error") or not isinstance(data.get("structured_output"), dict):
            raise AIError(f"Claude session error: {str(data.get('result'))[:200]}")
        out = data["structured_output"]
        out["model"] = next(iter(data.get("modelUsage") or {}), model)
        log.info("claude session answered in %.1fs (cost about $%.3f)", (data.get("duration_ms") or 0) / 1000, data.get("total_cost_usd") or 0)
        return out


PROVIDERS: dict[str, type[Provider]] = {p.name: p for p in (LocalOllama, OpenAICompatible, Claude, ClaudeBedrock, ClaudeSession)}


def resolve(name: str | None) -> str:
    """'auto' picks the best available: Claude API (key set) > Claude session on this computer > built-in offline."""
    if (name or "auto") != "auto":
        return name
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.environ.get("RECON_AI_SESSION", "1") != "0" and shutil.which("claude"):
        return "claude_session"
    return "offline"


def get(cfg: dict) -> Provider | None:
    """None means 'offline' - the built-in heuristics."""
    name = resolve(cfg.get("provider"))
    if name == "offline":
        return None
    if name not in PROVIDERS:
        raise AIError(f"unknown AI provider '{name}' (choose one of: auto, offline, {', '.join(PROVIDERS)})")
    return PROVIDERS[name](cfg)
