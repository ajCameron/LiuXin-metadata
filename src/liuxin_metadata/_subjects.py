"""Pure subject heading splitting and joining."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

_SPACE = re.compile(r"\s+")

def split_subjects(raw: str | None) -> list[str]:
    """
    Split a Subject field into subject headings, at semicolons only.

    A heading may hold commas (``History, Modern -- 20th century``), so only
    semicolons separate them. Space is collapsed; empty and repeated headings
    (case ignored) are dropped.

    Example:
        >>> split_subjects(" Sea  stories ; sea stories;;Whales ")
        ['Sea stories', 'Whales']


    :param raw: The field's text.
    :return: The headings.
    """
    headings: list[str] = []
    seen: set[str] = set()
    for part in (raw or "").split(";"):
        heading = _SPACE.sub(" ", part).strip()
        if heading and heading.lower() not in seen:
            seen.add(heading.lower())
            headings.append(heading)
    return headings


def join_subjects(subjects: Iterable[Any] | None) -> str:
    """
    Join subject headings for a single Subject field, as :func:`split_subjects` splits them.

    Example:
        >>> join_subjects(["History, Modern -- 20th century", " ", "Sea stories"])
        'History, Modern -- 20th century; Sea stories'


    :param subjects: The headings.
    :return: The field's text; empty when there are none.
    """
    return "; ".join(text for text in (_SPACE.sub(" ", str(s)).strip() for s in subjects or []) if text)
