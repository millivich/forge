"""LLM client integration: loads agent skills, calls Anthropic API, validates structured output."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict

import anthropic
import jsonschema

from .config import Config
from .models import AgentOutput

logger = logging.getLogger(__name__)

_SCHEMA_PATH = Path(__file__).parent.parent / "schemas" / "agent_output.json"


class AgentFailedError(Exception):
    """Raised when an agent fails output validation after one repair retry."""


class AgentRunner:
    def __init__(self, config: Config):
        self.config = config
        self.client = anthropic.Anthropic(api_key=config.anthropic_api_key)
        self._skill_cache: Dict[str, str] = {}
        self._schema = self._load_schema()

    def _load_schema(self) -> dict:
        try:
            with open(_SCHEMA_PATH) as f:
                return json.load(f)
        except Exception as exc:
            logger.warning("Could not load agent_output.json schema: %s", exc)
            return {}

    def load_skill(self, agent_key: str) -> str:
        if agent_key in self._skill_cache:
            return self._skill_cache[agent_key]
        skills_dir = Path(self.config.skills_path)
        skill_file = skills_dir / f"{agent_key}.md"
        if not skill_file.exists():
            raise FileNotFoundError(f"Skill file not found: {skill_file}")
        content = skill_file.read_text(encoding="utf-8")
        self._skill_cache[agent_key] = content
        return content

    def _build_messages(self, agent_key: str, context: Dict[str, Any]) -> list:
        skill_text = self.load_skill(agent_key)
        brs_json = context.get("brs_json", "{}")
        narrative = context.get("narrative", "")
        prior_context = context.get("prior_summaries", "")

        user_parts = [f"## BRS Document (current state)\n```json\n{brs_json}\n```"]
        if narrative:
            user_parts.append(f"\n## Initial Narrative\n{narrative}")
        if prior_context:
            user_parts.append(f"\n## Context from Prior Agents\n{prior_context}")
        user_parts.append("\n\nPlease analyse the BRS and respond with ONLY the required JSON object.")

        return [
            {"role": "user", "content": "\n".join(user_parts)},
        ]

    def _call_llm(self, system: str, messages: list) -> str:
        response = self.client.messages.create(
            model=self.config.llm_model,
            max_tokens=4096,
            system=system,
            messages=messages,
        )
        return response.content[0].text

    def _extract_json(self, raw: str) -> str:
        """Strip markdown fences and extract JSON content."""
        # Remove ```json ... ``` or ``` ... ``` blocks
        raw = raw.strip()
        fence_match = re.search(r"```(?:json)?\s*([\s\S]+?)\s*```", raw)
        if fence_match:
            return fence_match.group(1)
        # Try to find first { to last }
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1 and end > start:
            return raw[start : end + 1]
        return raw

    def _parse_and_validate(self, raw: str) -> dict:
        """Parse JSON and validate against schema. Raises ValueError on failure."""
        extracted = self._extract_json(raw)
        data = json.loads(extracted)
        if self._schema:
            jsonschema.validate(instance=data, schema=self._schema)
        # Enforce list length limits
        if len(data.get("issues", [])) > 12:
            data["issues"] = data["issues"][:12]
        if len(data.get("clarifying_questions", [])) > 3:
            data["clarifying_questions"] = data["clarifying_questions"][:3]
        if len(data.get("patches", [])) > 10:
            data["patches"] = data["patches"][:10]
        # Enforce summary length
        summary = data.get("summary", "")
        lines = summary.split("\n")
        if len(lines) > 3:
            data["summary"] = "\n".join(lines[:3])
        return data

    def _repair_json(self, bad_output: str, agent_key: str) -> dict:
        """One-shot repair: ask LLM to fix its malformed output."""
        logger.info("Attempting JSON repair for agent '%s'", agent_key)
        repair_prompt = (
            "The following text was supposed to be a JSON object matching the agent output schema "
            "(with keys: passed, score, issues, clarifying_questions, patches, summary), "
            "but it could not be parsed. Please return ONLY a corrected, valid JSON object.\n\n"
            f"Bad output:\n{bad_output}"
        )
        raw = self._call_llm(
            system="You are a JSON repair assistant. Return ONLY valid JSON, no other text.",
            messages=[{"role": "user", "content": repair_prompt}],
        )
        return self._parse_and_validate(raw)

    def run_agent(self, agent_key: str, context: Dict[str, Any]) -> dict:
        """
        Execute an agent: load skill, call LLM, validate output.
        Retries JSON repair once on parse/validation failure.
        Raises AgentFailedError if both attempts fail.
        """
        skill = self.load_skill(agent_key)
        messages = self._build_messages(agent_key, context)

        logger.info("Running agent: %s", agent_key)
        raw = self._call_llm(system=skill, messages=messages)

        try:
            result = self._parse_and_validate(raw)
            logger.info("Agent '%s' completed: passed=%s score=%.2f", agent_key, result.get("passed"), result.get("score", 0))
            return result
        except (json.JSONDecodeError, jsonschema.ValidationError, ValueError, KeyError) as exc:
            logger.warning("Agent '%s' output validation failed: %s. Attempting repair.", agent_key, exc)

        try:
            result = self._repair_json(raw, agent_key)
            logger.info("Agent '%s' repaired successfully.", agent_key)
            return result
        except (json.JSONDecodeError, jsonschema.ValidationError, ValueError, KeyError) as exc:
            logger.error("Agent '%s' repair failed: %s", agent_key, exc)
            raise AgentFailedError(
                f"Agent '{agent_key}' returned invalid output that could not be repaired. "
                f"Raw output (first 500 chars): {raw[:500]}"
            ) from exc
