from __future__ import annotations

import json
from pathlib import Path

import pytest

import review_lib.commands as commands
from review_lib.commands import due, submit, sync


def write_ready(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        """---
内化: true
review:
  state: new
---
# Concept

## Overview

Main idea.

## 内化

我理解这是一个可以被复习巩固的知识点。
""",
        encoding="utf-8",
    )


def test_sync_due_submit_flow(tmp_path: Path):
    article = tmp_path / "wiki" / "topic" / "concept.md"
    write_ready(article)

    sync_result = sync(tmp_path / "wiki", tmp_path)
    due_result = due(tmp_path / "wiki", tmp_path, at_iso="2026-04-13T09:00:00+00:00")
    submit_result = submit(
        tmp_path / "wiki",
        tmp_path,
        article_path="wiki/topic/concept.md",
        rating="Good",
        answer_summary="用户解释了核心概念。",
        reviewed_at_iso="2026-04-13T09:10:00+08:00",
    )

    state_path = tmp_path / "wiki" / "review-state.json"
    log_path = tmp_path / "wiki" / "review-log.jsonl"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    log_event = json.loads(log_path.read_text(encoding="utf-8").splitlines()[0])

    assert sync_result["initialized"] == ["wiki/topic/concept.md"]
    assert sync_result["issues"] == []
    assert sync_result["card_count"] == 1
    assert due_result["due"][0]["article_path"] == "wiki/topic/concept.md"
    assert due_result["due"][0]["internalization"] == "我理解这是一个可以被复习巩固的知识点。"
    assert submit_result["article_path"] == "wiki/topic/concept.md"
    assert submit_result["rating"] == "Good"
    assert submit_result["next_due"] is not None
    assert state["cards"]["wiki/topic/concept.md"]["card"]["last_review"] == (
        "2026-04-13T01:10:00+00:00"
    )
    assert log_event["rating"] == "Good"
    assert log_event["answer_summary"] == "用户解释了核心概念。"
    assert log_event["fsrs_review_log"]["rating"] == 3
    assert "last_reviewed: '2026-04-13T01:10:00+00:00'" in article.read_text(encoding="utf-8")


def test_sync_updates_existing_article_yaml_summary(tmp_path: Path):
    article = tmp_path / "wiki" / "topic" / "concept.md"
    write_ready(article)
    sync(tmp_path / "wiki", tmp_path)

    article.write_text(
        article.read_text(encoding="utf-8").replace("state: Learning", "state: stale"),
        encoding="utf-8",
    )

    result = sync(tmp_path / "wiki", tmp_path)

    assert result["initialized"] == []
    assert "state: Learning" in article.read_text(encoding="utf-8")


def test_due_skips_card_changed_to_not_internalized(tmp_path: Path):
    article = tmp_path / "wiki" / "topic" / "concept.md"
    write_ready(article)
    sync(tmp_path / "wiki", tmp_path)

    article.write_text(
        article.read_text(encoding="utf-8").replace("内化: true", "内化: false"),
        encoding="utf-8",
    )

    sync_result = sync(tmp_path / "wiki", tmp_path)
    result = due(tmp_path / "wiki", tmp_path, at_iso="2026-04-13T09:00:00+00:00")
    state = json.loads((tmp_path / "wiki" / "review-state.json").read_text(encoding="utf-8"))

    assert result["due"] == []
    assert sync_result["issues"] == [
        {
            "path": "wiki/topic/concept.md",
            "code": "orphaned_state_record",
            "message": "状态文件中的文章不再是可复习条目",
        }
    ]
    assert result["issues"] == sync_result["issues"]
    assert "wiki/topic/concept.md" in state["cards"]


def test_due_skips_deleted_article_without_crashing(tmp_path: Path):
    article = tmp_path / "wiki" / "topic" / "concept.md"
    write_ready(article)
    sync(tmp_path / "wiki", tmp_path)
    article.unlink()

    sync_result = sync(tmp_path / "wiki", tmp_path)
    result = due(tmp_path / "wiki", tmp_path, at_iso="2026-04-13T09:00:00+00:00")
    state = json.loads((tmp_path / "wiki" / "review-state.json").read_text(encoding="utf-8"))

    assert result["due"] == []
    assert sync_result["issues"] == [
        {
            "path": "wiki/topic/concept.md",
            "code": "orphaned_state_record",
            "message": "状态文件中的文章不再是可复习条目",
        }
    ]
    assert result["issues"] == sync_result["issues"]
    assert "wiki/topic/concept.md" in state["cards"]


def test_submit_rejects_not_internalized_article_before_mutation(tmp_path: Path):
    article = tmp_path / "wiki" / "topic" / "concept.md"
    write_ready(article)
    sync(tmp_path / "wiki", tmp_path)
    before_state = json.loads((tmp_path / "wiki" / "review-state.json").read_text(encoding="utf-8"))
    before_text = article.read_text(encoding="utf-8")
    article.write_text(before_text.replace("内化: true", "内化: false"), encoding="utf-8")
    changed_text = article.read_text(encoding="utf-8")

    with pytest.raises(ValueError, match="not reviewable"):
        submit(
            tmp_path / "wiki",
            tmp_path,
            article_path="wiki/topic/concept.md",
            rating="Good",
            answer_summary="用户解释了核心概念。",
            reviewed_at_iso="2026-04-13T09:10:00+08:00",
        )

    after_state = json.loads((tmp_path / "wiki" / "review-state.json").read_text(encoding="utf-8"))
    assert (
        after_state["cards"]["wiki/topic/concept.md"]["card"]
        == before_state["cards"]["wiki/topic/concept.md"]["card"]
    )
    assert not (tmp_path / "wiki" / "review-log.jsonl").exists()
    assert article.read_text(encoding="utf-8") == changed_text


def test_submit_does_not_advance_state_or_log_when_yaml_update_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    article = tmp_path / "wiki" / "topic" / "concept.md"
    write_ready(article)
    sync(tmp_path / "wiki", tmp_path)
    before_state = json.loads((tmp_path / "wiki" / "review-state.json").read_text(encoding="utf-8"))
    injected = RuntimeError("injected yaml failure")

    def fail_update_review_summary(path: Path, review: dict[str, object]) -> None:
        raise injected

    monkeypatch.setattr(commands, "update_review_summary", fail_update_review_summary)

    with pytest.raises(RuntimeError, match="injected yaml failure"):
        submit(
            tmp_path / "wiki",
            tmp_path,
            article_path="wiki/topic/concept.md",
            rating="Good",
            answer_summary="用户解释了核心概念。",
            reviewed_at_iso="2026-04-13T09:10:00+08:00",
        )

    after_state = json.loads((tmp_path / "wiki" / "review-state.json").read_text(encoding="utf-8"))
    assert (
        after_state["cards"]["wiki/topic/concept.md"]["card"]
        == before_state["cards"]["wiki/topic/concept.md"]["card"]
    )
    assert not (tmp_path / "wiki" / "review-log.jsonl").exists()
