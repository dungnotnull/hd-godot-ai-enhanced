"""
llm_client.py — Unified Claude / OpenAI / Ollama client with retry and cost tracking
Provider priority: Claude → OpenAI → Ollama
"""

import asyncio
import json
import logging
import os
import time
from pathlib import Path
from typing import AsyncIterator, Optional

log = logging.getLogger("godot_ai.llm_client")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

DEFAULT_MODELS = {
    "claude": os.getenv("CLAUDE_MODEL", "claude-opus-4-8"),
    "openai": os.getenv("OPENAI_MODEL", "gpt-4o"),
    "ollama": os.getenv("OLLAMA_MODEL", "llama3"),
}

COST_PER_1K_TOKENS = {
    "claude-opus-4-8": {"input": 0.015, "output": 0.075},
    "claude-sonnet-4-6": {"input": 0.003, "output": 0.015},
    "gpt-4o": {"input": 0.005, "output": 0.015},
    "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
    "llama3": {"input": 0.0, "output": 0.0},
    "mistral": {"input": 0.0, "output": 0.0},
}

MAX_RETRIES = 3
RETRY_DELAYS = [1.0, 2.0, 4.0]

USE_CASE_TOKEN_LIMITS = {
    "npc_dialogue": 150,
    "level_design": 1500,
    "research_synthesis": 2000,
    "memory_consolidation": 200,
    "default": 500,
}


class LLMClient:
    def __init__(self, memory=None):
        self.memory = memory
        self._providers = self._build_provider_list()

    def _build_provider_list(self) -> list[str]:
        providers = []
        if ANTHROPIC_API_KEY:
            providers.append("claude")
        if OPENAI_API_KEY:
            providers.append("openai")
        providers.append("ollama")
        return providers

    async def complete(
        self,
        system: str,
        user: str,
        max_tokens: Optional[int] = None,
        use_case: str = "default",
        stream: bool = False,
    ) -> str:
        max_tokens = max_tokens or USE_CASE_TOKEN_LIMITS.get(use_case, 500)
        last_error = None

        for provider in self._providers:
            for attempt in range(MAX_RETRIES):
                try:
                    start = time.time()
                    if provider == "claude":
                        result = await self._claude_complete(system, user, max_tokens)
                    elif provider == "openai":
                        result = await self._openai_complete(system, user, max_tokens)
                    else:
                        result = await self._ollama_complete(system, user, max_tokens)

                    latency_ms = int((time.time() - start) * 1000)
                    log.debug(f"{provider} [{use_case}] {latency_ms}ms")
                    await self._log_cost(provider, result, use_case)
                    return result["text"]

                except RateLimitError as e:
                    log.warning(f"{provider} rate limited: {e}; switching provider")
                    last_error = e
                    break
                except (NetworkError, TimeoutError) as e:
                    if attempt < MAX_RETRIES - 1:
                        await asyncio.sleep(RETRY_DELAYS[attempt])
                    last_error = e
                except Exception as e:
                    log.error(f"{provider} unexpected error: {e}")
                    last_error = e
                    break

        log.error(f"All LLM providers failed. Last error: {last_error}")
        raise RuntimeError(f"All LLM providers failed: {last_error}")

    async def stream_complete(
        self,
        system: str,
        user: str,
        max_tokens: int = 500,
        use_case: str = "default",
    ) -> AsyncIterator[str]:
        for provider in self._providers:
            try:
                if provider == "claude":
                    async for chunk in self._claude_stream(system, user, max_tokens):
                        yield chunk
                    return
                elif provider == "openai":
                    async for chunk in self._openai_stream(system, user, max_tokens):
                        yield chunk
                    return
                else:
                    text = await self._ollama_complete(system, user, max_tokens)
                    yield text["text"]
                    return
            except Exception as e:
                log.warning(f"{provider} stream failed: {e}")
        raise RuntimeError("All streaming providers failed")

    # ── Claude ─────────────────────────────────────────────────────────────

    async def _claude_complete(self, system: str, user: str, max_tokens: int) -> dict:
        try:
            import anthropic
        except ImportError:
            raise NetworkError("anthropic package not installed")

        client = anthropic.AsyncAnthropic(api_key=ANTHROPIC_API_KEY)
        model = DEFAULT_MODELS["claude"]

        try:
            response = await client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            text = response.content[0].text
            return {
                "text": text,
                "model": model,
                "provider": "claude",
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
            }
        except anthropic.RateLimitError as e:
            raise RateLimitError(str(e))
        except anthropic.APIConnectionError as e:
            raise NetworkError(str(e))

    async def _claude_stream(self, system: str, user: str, max_tokens: int) -> AsyncIterator[str]:
        try:
            import anthropic
        except ImportError:
            raise NetworkError("anthropic package not installed")

        client = anthropic.AsyncAnthropic(api_key=ANTHROPIC_API_KEY)
        async with client.messages.stream(
            model=DEFAULT_MODELS["claude"],
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        ) as stream:
            async for text in stream.text_stream:
                yield text

    # ── OpenAI ─────────────────────────────────────────────────────────────

    async def _openai_complete(self, system: str, user: str, max_tokens: int) -> dict:
        try:
            import openai
        except ImportError:
            raise NetworkError("openai package not installed")

        client = openai.AsyncOpenAI(api_key=OPENAI_API_KEY)
        model = DEFAULT_MODELS["openai"]

        try:
            response = await client.chat.completions.create(
                model=model,
                max_tokens=max_tokens,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
            text = response.choices[0].message.content
            return {
                "text": text,
                "model": model,
                "provider": "openai",
                "input_tokens": response.usage.prompt_tokens,
                "output_tokens": response.usage.completion_tokens,
            }
        except openai.RateLimitError as e:
            raise RateLimitError(str(e))
        except openai.APIConnectionError as e:
            raise NetworkError(str(e))

    async def _openai_stream(self, system: str, user: str, max_tokens: int) -> AsyncIterator[str]:
        try:
            import openai
        except ImportError:
            raise NetworkError("openai package not installed")

        client = openai.AsyncOpenAI(api_key=OPENAI_API_KEY)
        stream = await client.chat.completions.create(
            model=DEFAULT_MODELS["openai"],
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            stream=True,
        )
        async for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    # ── Ollama ─────────────────────────────────────────────────────────────

    async def _ollama_complete(self, system: str, user: str, max_tokens: int) -> dict:
        import urllib.request
        import urllib.error

        payload = json.dumps({
            "model": DEFAULT_MODELS["ollama"],
            "prompt": f"System: {system}\n\nUser: {user}\n\nAssistant:",
            "stream": False,
            "options": {"num_predict": max_tokens, "temperature": 0.7},
        }).encode()

        try:
            req = urllib.request.Request(
                f"{OLLAMA_BASE_URL}/api/generate",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            response = await asyncio.get_event_loop().run_in_executor(
                None, lambda: urllib.request.urlopen(req, timeout=60).read().decode()
            )
            data = json.loads(response)
            text = data.get("response", "")
            return {
                "text": text,
                "model": DEFAULT_MODELS["ollama"],
                "provider": "ollama",
                "input_tokens": data.get("prompt_eval_count", 0),
                "output_tokens": data.get("eval_count", 0),
            }
        except urllib.error.URLError as e:
            raise NetworkError(f"Ollama unreachable: {e}")

    # ── Cost Tracking ──────────────────────────────────────────────────────

    async def _log_cost(self, provider: str, result: dict, use_case: str):
        if self.memory is None:
            return
        model = result.get("model", "unknown")
        costs = COST_PER_1K_TOKENS.get(model, {"input": 0.0, "output": 0.0})
        in_tokens = result.get("input_tokens", 0)
        out_tokens = result.get("output_tokens", 0)
        cost_usd = (in_tokens * costs["input"] + out_tokens * costs["output"]) / 1000
        try:
            await self.memory.log_llm_cost(
                provider=provider,
                model=model,
                use_case=use_case,
                input_tokens=in_tokens,
                output_tokens=out_tokens,
                cost_usd=cost_usd,
            )
        except Exception as e:
            log.debug(f"Cost logging failed: {e}")


class RateLimitError(Exception):
    pass

class NetworkError(Exception):
    pass

class TimeoutError(Exception):
    pass
