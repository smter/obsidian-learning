import json
from pathlib import Path

from review_lib.state_store import append_review_log, load_state, save_state


def test_load_state_creates_empty_state_when_missing(tmp_path: Path):
    assert load_state(tmp_path / "wiki") == {"version": 1, "cards": {}}


def test_save_and_load_state_round_trip(tmp_path: Path):
    wiki = tmp_path / "wiki"
    state = {"version": 1, "cards": {"wiki/topic/a.md": {"article_path": "wiki/topic/a.md"}}}

    save_state(wiki, state)

    assert load_state(wiki) == state


def test_append_review_log_writes_one_json_line(tmp_path: Path):
    wiki = tmp_path / "wiki"
    event = {
        "timestamp": "2026-04-13T09:10:00+08:00",
        "article_path": "wiki/topic/a.md",
        "rating": "Good",
    }

    append_review_log(wiki, event)

    lines = (wiki / "review-log.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0]) == event
