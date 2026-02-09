import json
from pathlib import Path

from easy_agent.session import SessionStore


def test_session_store_writes_artifacts(tmp_path: Path):
    store = SessionStore(str(tmp_path), "default")
    assert store.session_dir.exists()

    store.write_text(store.path("plan.md"), "# Run Plan")
    store.write_json(store.path("session-memory.json"), {"updated_at": "2026-02-08T00:00:00", "turns": []})
    store.append_jsonl(store.path("chat-log.jsonl"), {"role": "user", "text": "hi"})
    store.write_chat_exports(
        [{"role": "user", "text": "hi"}, {"role": "assistant", "text": "hello"}],
        {"profile": "default"},
    )

    assert store.path("plan.md").is_file()
    assert store.path("session-memory.json").is_file()
    assert store.path("chat-log.jsonl").is_file()
    assert store.path("chat-export.json").is_file()
    assert store.path("chat-export.md").is_file()

    payload = json.loads(store.path("chat-export.json").read_text(encoding="utf-8"))
    assert payload["metadata"]["profile"] == "default"
