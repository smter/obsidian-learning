from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fsrs import Card, Rating, Scheduler
from fsrs.card import CardDict

CardData = CardDict
ReviewSummary = dict[str, Any]


def scheduler() -> Scheduler:
    return Scheduler()


def new_card() -> Card:
    return Card()


def rating_from_name(name: str) -> Rating:
    try:
        return Rating[name]
    except KeyError as exc:
        allowed = ", ".join(rating.name for rating in Rating)
        raise ValueError(f"rating must be one of: {allowed}") from exc


def card_to_dict(card: Card) -> CardData:
    return card.to_dict()


def card_from_dict(data: CardData) -> Card:
    return Card.from_dict(data)


def review_card(
    card: Card,
    rating_name: str,
    reviewed_at: datetime,
) -> tuple[Card, Any]:
    reviewed_card, review_log = scheduler().review_card(
        card,
        rating_from_name(rating_name),
        reviewed_at.astimezone(UTC),
    )
    return reviewed_card, review_log


def summary(card: Card, at: datetime | None = None) -> ReviewSummary:
    current = at.astimezone(UTC) if at else datetime.now(UTC)
    return {
        "state": card.state.name,
        "due": card.due.isoformat(),
        "last_reviewed": card.last_review.isoformat() if card.last_review else None,
        "difficulty": card.difficulty,
        "stability": card.stability,
        "retrievability": scheduler().get_card_retrievability(card, current),
    }
