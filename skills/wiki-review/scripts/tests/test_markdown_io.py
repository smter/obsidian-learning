from pathlib import Path

from review_lib.markdown_io import (
    extract_internalization,
    parse_article,
    scan_articles,
    update_review_summary,
)


def write_note(path: Path, internalized: str, internalization: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"""---
内化: {internalized}
review:
  state: new
---
# Concept

## Overview

Main idea.

## 内化

{internalization}
""",
        encoding="utf-8",
    )


def write_note_crlf(path: Path, internalized: str, internalization: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\r\n".join(
            [
                "---",
                f"内化: {internalized}",
                "review:",
                "  state: new",
                "---",
                "# Concept",
                "",
                "## Overview",
                "",
                "Main idea.",
                "",
                "## 内化",
                "",
                internalization,
                "",
            ]
        ),
        encoding="utf-8",
        newline="",
    )


def test_parse_article_reads_frontmatter_and_internalization(tmp_path: Path):
    path = tmp_path / "wiki" / "topic" / "concept.md"
    write_note(path, "true", "我的理解是核心概念可以被迁移使用。")

    article = parse_article(path, tmp_path)

    assert article.project_relative_path.as_posix() == "wiki/topic/concept.md"
    assert article.frontmatter["内化"] is True
    assert article.internalization == "我的理解是核心概念可以被迁移使用。"


def test_extract_internalization_stops_at_next_heading():
    body = "# A\n\n## 内化\n\n第一段。\n\n第二段。\n\n## See Also\n\n- x\n"

    assert extract_internalization(body) == "第一段。\n\n第二段。"


def test_scan_articles_only_returns_ready_notes(tmp_path: Path):
    wiki = tmp_path / "wiki"
    write_note(wiki / "topic" / "ready.md", "true", "我已经理解。")
    write_note(wiki / "topic" / "not-ready.md", "false", "还没标记。")
    write_note(wiki / "topic" / "empty.md", "true", "")

    result = scan_articles(wiki, tmp_path)

    assert [x.project_relative_path.as_posix() for x in result.ready] == ["wiki/topic/ready.md"]
    assert result.issues == [
        {
            "path": "wiki/topic/empty.md",
            "code": "empty_internalization",
            "message": "内化为 true 但缺少非空 ## 内化 段落",
        }
    ]


def test_scan_articles_reports_invalid_yaml_without_crashing(tmp_path: Path):
    wiki = tmp_path / "wiki"
    path = wiki / "topic" / "broken.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        """---
内化: true
review:
  state: [new
---
# Concept
""",
        encoding="utf-8",
    )

    result = scan_articles(wiki, tmp_path)

    assert result.ready == []
    assert result.issues == [
        {
            "path": "wiki/topic/broken.md",
            "code": "invalid_yaml",
            "message": "invalid_yaml",
        }
    ]


def test_scan_articles_accepts_crlf_frontmatter_ready_note(tmp_path: Path):
    wiki = tmp_path / "wiki"
    write_note_crlf(wiki / "topic" / "ready.md", "true", "我已经理解。")

    result = scan_articles(wiki, tmp_path)

    assert [x.project_relative_path.as_posix() for x in result.ready] == ["wiki/topic/ready.md"]
    assert result.issues == []


def test_update_review_summary_preserves_body(tmp_path: Path):
    path = tmp_path / "wiki" / "topic" / "concept.md"
    write_note(path, "true", "我的理解。")

    update_review_summary(
        path,
        {
            "state": "Review",
            "due": "2026-04-14T09:00:00+08:00",
            "last_reviewed": None,
            "difficulty": 4.2,
            "stability": 2.5,
            "retrievability": 0.9,
        },
    )

    text = path.read_text(encoding="utf-8")
    assert "state: Review" in text
    assert "due: '2026-04-14T09:00:00+08:00'" in text
    assert "last_reviewed: null" in text
    assert "## 内化\n\n我的理解。" in text
