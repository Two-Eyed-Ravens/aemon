"""Claude through the Claude Code CLI (subscription login, no API key), for compact runs only (DECISIONS 28 November).

A compact turn is the system prompt plus one user message (the current state), so one `claude -p` call per turn sends
exactly what the API backend would. The flags are the Claude Code judge's: the system prompt replaced, every tool and
MCP server off, no settings, sessions or project files, in an empty folder outside the repository. The CLI exposes no
temperature or output limit.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from aemon.agent.backends.claude_control import _bare_json
from aemon.common.paths import ROOT
from aemon.common.types import Json, Message, Schema

TIMEOUT_SECONDS = 600


class ClaudeCode:
    """Replies in the same plain JSON turn format as the API backend, from the same compact prompt."""

    def __init__(self, model: str, effort: str = 'medium') -> None:
        binary = shutil.which('claude')
        if binary is None:
            raise SystemExit('the claude CLI is not on PATH')
        self.binary, self.model, self.effort = binary, model, effort
        self.env = {key: value for key, value in os.environ.items() if key not in ('ANTHROPIC_API_KEY', 'CLAUDE_API_KEY')}
        self.env['DISABLE_AUTOUPDATER'] = '1'

    def __call__(self, messages: list[Message], seed: int, max_tokens: int, schema: Schema | None, temperature: float) -> Json:
        """seed, max_tokens, schema and temperature belong to the local server; the CLI takes none of them."""
        if len(messages) != 2 or messages[0]['role'] != 'system':
            raise ValueError('the Claude Code backend runs compact turns only: a system prompt and one state message')
        started = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix='agent-cc-') as work:
            if Path(work).resolve().is_relative_to(ROOT):
                raise ValueError('working folder inside the repository')
            system = Path(work) / 'system.txt'
            system.write_text(messages[0]['content'])
            flags = ['-p', '--model', self.model, '--effort', self.effort, '--system-prompt-file', str(system), '--tools', '',
                     '--strict-mcp-config', '--setting-sources', '', '--no-session-persistence', '--output-format', 'json',
                     '--exclude-dynamic-system-prompt-sections']  # fmt: skip
            result = subprocess.run(
                [self.binary, *flags], input=messages[1]['content'], text=True, capture_output=True, cwd=work, env=self.env, timeout=TIMEOUT_SECONDS
            )
        if result.returncode:
            raise RuntimeError(f'Claude Code call failed: {result.stdout[-300:]} {result.stderr[-300:]}')
        raw = json.loads(result.stdout)
        if raw.get('is_error') or raw.get('subtype') != 'success' or raw.get('num_turns') != 1:
            raise RuntimeError(f'Claude Code reported an error: {raw.get("subtype")}, {str(raw.get("result"))[:200]}')
        models = set(raw.get('modelUsage', {}))
        if models != {self.model}:
            raise RuntimeError(f'Claude Code used other models: {sorted(models)}')
        usage = raw.get('usage') or {}
        prompt = usage.get('input_tokens', 0) + usage.get('cache_read_input_tokens', 0) + usage.get('cache_creation_input_tokens', 0)
        return {
            'text': _bare_json(raw['result']),
            'prompt_tokens': prompt,
            'completion_tokens': usage.get('output_tokens', 0),
            'seconds': time.perf_counter() - started,
            'usd': 0.0,
            'notional_list_usd': raw.get('total_cost_usd'),
            'stop_reason': raw.get('stop_reason'),
        }
