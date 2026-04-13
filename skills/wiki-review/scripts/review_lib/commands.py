from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from review_lib.fsrs_adapter import (
    card_from_dict,
    card_to_dict,
    new_card,
    review_card,
    summary,
)
from review_lib.markdown_io import Article, parse_article, scan_articles, update_review_summary
from review_lib.state_store import append_review_log, load_state, save_state


def parse_time(value: str | None) -> datetime:
    if value is None:
        return datetime.now(UTC)

    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _project_relative_article_path(project_root: Path, article_path: str) -> Path:
    root = project_root.resolve()
    requested = Path(article_path)
    resolved = requested.resolve() if requested.is_absolute() else (root / requested).resolve()

    try:
        return resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError(
            f"article is not reviewable: {article_path} is outside project_root"
        ) from exc


def _require_reviewable_article(project_root: Path, article_path: str) -> Article:
    root = project_root.resolve()
    relative_path = _project_relative_article_path(root, article_path)
    path = root / relative_path
    article_label = relative_path.as_posix()

    if not path.exists():
        raise ValueError(f"article is not reviewable: {article_label} does not exist")

    try:
        article = parse_article(path, root)
    except ValueError as exc:
        raise ValueError(f"article is not reviewable: {article_label} has invalid YAML") from exc

    if article.frontmatter.get("内化") is not True:
        raise ValueError(f"article is not reviewable: {article_label} is not internalized")

    if not article.internalization:
        raise ValueError(f"article is not reviewable: {article_label} has empty internalization")

    return article


def _orphaned_state_issues(cards: dict[str, Any], ready_keys: set[str]) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    for key in sorted(cards):
        if key in ready_keys:
            continue

        issues.append(
            {
                "path": key,
                "code": "orphaned_state_record",
                "message": "状态文件中的文章不再是可复习条目",
            }
        )

    return issues


def sync(wiki_root: Path, project_root: Path) -> dict[str, Any]:
    scan = scan_articles(wiki_root, project_root)
    state = load_state(wiki_root)
    cards = state.setdefault("cards", {})
    ready_keys = {article.project_relative_path.as_posix() for article in scan.ready}
    initialized: list[str] = []

    for article in scan.ready:
        key = article.project_relative_path.as_posix()
        if key in cards:
            item = cards[key]
            review = summary(card_from_dict(item["card"]))
            item.update(review)
            update_review_summary(article.path, review)
            continue

        card = new_card()
        review = summary(card)
        cards[key] = {
            "article_path": key,
            **review,
            "card": card_to_dict(card),
        }
        update_review_summary(article.path, review)
        initialized.append(key)

    save_state(wiki_root, state)
    return {
        "initialized": initialized,
        "issues": scan.issues + _orphaned_state_issues(cards, ready_keys),
        "card_count": len(cards),
    }


def due(wiki_root: Path, project_root: Path, at_iso: str | None = None) -> dict[str, Any]:
    sync_result = sync(wiki_root, project_root)
    ready_articles = {
        article.project_relative_path.as_posix(): article
        for article in scan_articles(wiki_root, project_root).ready
    }
    state = load_state(wiki_root)
    at = parse_time(at_iso)
    items: list[dict[str, Any]] = []

    for key, item in sorted(state["cards"].items()):
        article = ready_articles.get(key)
        if article is None:
            continue

        card = card_from_dict(item["card"])
        if card.due > at:
            continue

        items.append(
            {
                "article_path": key,
                "internalization": article.internalization,
                "due": card.due.isoformat(),
            }
        )

    return {
        "due": items,
        "issues": sync_result["issues"],
        "initialized": sync_result["initialized"],
    }


def submit(
    wiki_root: Path,
    project_root: Path,
    article_path: str,
    rating: str,
    answer_summary: str,
    reviewed_at_iso: str | None = None,
) -> dict[str, Any]:
    reviewed_at = parse_time(reviewed_at_iso)
    article = _require_reviewable_article(project_root, article_path)
    state = load_state(wiki_root)
    cards = state["cards"]
    article_key = article.project_relative_path.as_posix()
    item = cards[article_key]

    card, review_log = review_card(card_from_dict(item["card"]), rating, reviewed_at)
    review = summary(card, reviewed_at)
    event = {
        "timestamp": reviewed_at.isoformat(),
        "article_path": article_key,
        "rating": rating,
        "answer_summary": answer_summary,
        "next_due": review["due"],
        "fsrs_review_log": review_log.to_dict(),
    }

    update_review_summary(article.path, review)
    append_review_log(wiki_root, event)

    item.update(review)
    item["card"] = card_to_dict(card)
    save_state(wiki_root, state)

    return {
        "article_path": article_key,
        "rating": rating,
        "next_due": review["due"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wiki_review")
    parser.add_argument("--wiki-root", default="wiki")
    parser.add_argument("--project-root", default=".")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("sync")

    due_parser = subparsers.add_parser("due")
    due_parser.add_argument("--at")

    submit_parser = subparsers.add_parser("submit")
    submit_parser.add_argument("--article", required=True)
    submit_parser.add_argument("--rating", choices=["Again", "Hard", "Good", "Easy"], required=True)
    submit_parser.add_argument("--answer-summary", required=True)
    submit_parser.add_argument("--reviewed-at")

    args = parser.parse_args(argv)
    wiki_root = Path(args.wiki_root)
    project_root = Path(args.project_root)

    if args.command == "sync":
        output = sync(wiki_root, project_root)
    elif args.command == "due":
        output = due(wiki_root, project_root, at_iso=args.at)
    else:
        output = submit(
            wiki_root,
            project_root,
            article_path=args.article,
            rating=args.rating,
            answer_summary=args.answer_summary,
            reviewed_at_iso=args.reviewed_at,
        )

    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0
