from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import yaml


@dataclass(frozen=True)
class Article:
    path: Path
    project_relative_path: Path
    frontmatter: dict[str, Any]
    body: str
    internalization: str


@dataclass(frozen=True)
class ScanResult:
    ready: list[Article]
    issues: list[dict[str, str]]


def split_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    text = text.replace("\r\n", "\n")
    if not text.startswith("---\n"):
        return {}, text

    end = text.find("\n---\n", 4)
    if end == -1:
        raise ValueError("frontmatter_start_without_end")

    try:
        loaded = yaml.safe_load(text[4:end])
    except yaml.YAMLError as exc:
        raise ValueError("invalid_yaml") from exc
    if loaded is None:
        data: dict[str, Any] = {}
    elif isinstance(loaded, dict):
        data = cast(dict[str, Any], loaded)
    else:
        raise ValueError("frontmatter_not_mapping")

    return data, text[end + 5 :]


def extract_internalization(body: str) -> str:
    lines = body.splitlines()
    start: int | None = None
    for index, line in enumerate(lines):
        if line.strip() == "## 内化":
            start = index + 1
            break

    if start is None:
        return ""

    collected: list[str] = []
    for line in lines[start:]:
        if line.startswith("## ") and line.strip() != "## 内化":
            break
        collected.append(line)

    return "\n".join(collected).strip()


def parse_article(path: Path, project_root: Path) -> Article:
    frontmatter, body = split_frontmatter(path.read_text(encoding="utf-8"))
    return Article(
        path=path,
        project_relative_path=path.relative_to(project_root),
        frontmatter=frontmatter,
        body=body,
        internalization=extract_internalization(body),
    )


def scan_articles(wiki_root: Path, project_root: Path) -> ScanResult:
    ready: list[Article] = []
    issues: list[dict[str, str]] = []

    for path in sorted(wiki_root.glob("*/*.md")):
        try:
            article = parse_article(path, project_root)
        except ValueError as exc:
            issues.append(
                {
                    "path": path.relative_to(project_root).as_posix(),
                    "code": "invalid_yaml",
                    "message": str(exc),
                }
            )
            continue

        if article.frontmatter.get("内化") is not True:
            continue

        if not article.internalization:
            issues.append(
                {
                    "path": article.project_relative_path.as_posix(),
                    "code": "empty_internalization",
                    "message": "内化为 true 但缺少非空 ## 内化 段落",
                }
            )
            continue

        ready.append(article)

    return ScanResult(ready=ready, issues=issues)


def update_review_summary(path: Path, review: dict[str, Any]) -> None:
    frontmatter, body = split_frontmatter(path.read_text(encoding="utf-8"))
    frontmatter["review"] = review
    rendered = yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).strip()
    path.write_text(f"---\n{rendered}\n---\n{body}", encoding="utf-8")
