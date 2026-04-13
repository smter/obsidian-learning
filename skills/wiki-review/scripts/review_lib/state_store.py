from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_state(wiki_root: Path) -> dict[str, Any]:
    path = wiki_root / "review-state.json"
    if not path.exists():
        return {"version": 1, "cards": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(wiki_root: Path, state: dict[str, Any]) -> None:
    wiki_root.mkdir(parents=True, exist_ok=True)
    (wiki_root / "review-state.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def append_review_log(wiki_root: Path, event: dict[str, Any]) -> None:
    wiki_root.mkdir(parents=True, exist_ok=True)
    with (wiki_root / "review-log.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")
