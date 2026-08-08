"""Markdown loading that turns prose into addressable records.

Two shapes appear in ``data/``. ``customer_feedback.md`` is a list of reviews
keyed ``**Review #NNNN**`` with the body in a blockquote; ``launch_notes.md`` is
dated ``## YYYY-MM-DD`` sections of bullets. Both are segmented here so a risk
can cite ``Review #4502`` or ``2026-02-26 bullet 2`` rather than the whole file.

Wrapped lines are joined and whitespace collapsed, which is also what makes the
``span in source_text`` check in ``app/extraction/validator.py`` meaningful: the
model is shown exactly the normalised text its span must be a substring of.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from app.loaders.base import LoaderError, read_text

_REVIEW_HEADER = re.compile(r"^\*\*Review\s+#(?P<review_id>\d+)\*\*\s*(?P<rest>.*)$")
_NOTE_SECTION = re.compile(r"^##\s+(?P<date>\d{4}-\d{2}-\d{2})\s*(?:[—-]+\s*(?P<title>.*?))?\s*$")
_BULLET = re.compile(r"^(?P<indent>\s*)[-*]\s+(?P<text>.+)$")
_SIZE = re.compile(r",\s*size\s+(?P<size>[\w\d]+)\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class MarkdownReview:
    review_id: str
    locator: str
    product_name: str | None
    size: str | None
    rating: int | None
    review_date: str | None
    verified: bool
    text: str


@dataclass(frozen=True)
class MarkdownNoteBullet:
    section_date: str
    section_title: str
    bullet_index: int
    locator: str
    text: str


@dataclass(frozen=True)
class MarkdownDocument:
    source_file: str
    reviews: tuple[MarkdownReview, ...] = ()
    note_bullets: tuple[MarkdownNoteBullet, ...] = ()
    warnings: tuple[str, ...] = field(default_factory=tuple)


def _normalize(lines: list[str]) -> str:
    return re.sub(r"\s+", " ", " ".join(lines)).strip()


def _parse_review_header(review_id: str, rest: str) -> dict[str, object]:
    parts = [segment.strip() for segment in re.split(r"\s+[—–]\s+", rest.strip(" —–")) if segment]
    product_name: str | None = None
    size: str | None = None
    rating: int | None = None
    review_date: str | None = None
    verified = False

    for part in parts:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", part):
            review_date = part
        elif "★" in part or "☆" in part:
            rating = part.count("★")
        elif part.lower().startswith(("verified", "not verified")):
            verified = part.lower() == "verified purchase"
        elif product_name is None:
            match = _SIZE.search(part)
            if match:
                size = match.group("size")
                product_name = part[: match.start()].strip()
            else:
                product_name = part

    return {
        "review_id": review_id,
        "product_name": product_name,
        "size": size,
        "rating": rating,
        "review_date": review_date,
        "verified": verified,
    }


def load_markdown(path: Path) -> MarkdownDocument:
    text = read_text(path)
    lines = text.splitlines()

    reviews: list[MarkdownReview] = []
    bullets: list[MarkdownNoteBullet] = []
    warnings: list[str] = []

    pending_header: dict[str, object] | None = None
    pending_body: list[str] = []

    section_date: str | None = None
    section_title = ""
    bullet_index = 0
    open_bullet: list[str] | None = None
    open_bullet_index = 0

    def close_review() -> None:
        nonlocal pending_header, pending_body
        if pending_header is None:
            return
        body = _normalize(pending_body)
        review_id = str(pending_header["review_id"])
        if not body:
            warnings.append(f"Review #{review_id}: no review body found")
        else:
            reviews.append(
                MarkdownReview(
                    locator=f"Review #{review_id}",
                    text=body,
                    **pending_header,  # type: ignore[arg-type]
                )
            )
        pending_header = None
        pending_body = []

    def close_bullet() -> None:
        nonlocal open_bullet, open_bullet_index
        if open_bullet is None or section_date is None:
            open_bullet = None
            return
        body = _normalize(open_bullet)
        if body:
            bullets.append(
                MarkdownNoteBullet(
                    section_date=section_date,
                    section_title=section_title,
                    bullet_index=open_bullet_index,
                    locator=f"{section_date} bullet {open_bullet_index}",
                    text=body,
                )
            )
        open_bullet = None

    for line in lines:
        stripped = line.strip()

        section_match = _NOTE_SECTION.match(line)
        if section_match:
            close_review()
            close_bullet()
            section_date = section_match.group("date")
            section_title = (section_match.group("title") or "").strip()
            bullet_index = 0
            continue

        review_match = _REVIEW_HEADER.match(stripped)
        if review_match:
            close_review()
            close_bullet()
            pending_header = _parse_review_header(
                review_match.group("review_id"), review_match.group("rest")
            )
            continue

        if pending_header is not None:
            if stripped.startswith(">"):
                pending_body.append(stripped.lstrip("> ").strip())
                continue
            if stripped == "" or stripped.startswith("---"):
                close_review()
                continue
            close_review()

        if section_date is not None:
            bullet_match = _BULLET.match(line)
            if bullet_match:
                close_bullet()
                bullet_index += 1
                open_bullet_index = bullet_index
                open_bullet = [bullet_match.group("text").strip()]
                continue
            if open_bullet is not None:
                if stripped == "":
                    close_bullet()
                elif line.startswith((" ", "\t")):
                    open_bullet.append(stripped)
                else:
                    close_bullet()

    close_review()
    close_bullet()

    if not reviews and not bullets:
        raise LoaderError(f"{path.name} contains no reviews or dated note bullets")

    return MarkdownDocument(
        source_file=path.name,
        reviews=tuple(reviews),
        note_bullets=tuple(bullets),
        warnings=tuple(warnings),
    )
