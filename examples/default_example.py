from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from easy_agent import ask


def _load_env() -> None:
    env = Path('.env')
    if not env.is_file():
        return
    for raw in env.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        if k and (k not in os.environ or not os.environ.get(k)):
            os.environ[k] = v.strip().strip('"').strip("'")


def main() -> None:
    _load_env()
    provider = os.getenv('AGENT_PROVIDER', 'openai').lower()
    model = os.getenv('AGENT_MODEL', 'gpt-5-nano')
    base_url = os.getenv('AGENT_BASE_URL')
    api_key = os.getenv('OPENAI_API_KEY')
    if provider == 'openrouter':
        api_key = os.getenv('OPENROUTER_API_KEY') or os.getenv('openrouter_api_key')
        base_url = base_url or os.getenv('OPENROUTER_BASE_URL', 'https://openrouter.ai/api/v1')

    result = ask(
        'Research 3 practical ways to reduce CI costs in software teams and summarize them in bullets.',
        profile='default',
        model=model,
        api_key=api_key,
        base_url=base_url,
        environment_backend='local',
        workspace_root=str(Path.cwd()),
    )
    print(result.final_answer)


if __name__ == '__main__':
    main()
