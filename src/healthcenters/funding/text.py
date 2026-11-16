"""Plain-text and date helpers for the funding part.

Agency free text arrives as HTML and sometimes names a person's email address or phone number.
These helpers turn HTML into plain text, take email addresses and phone numbers out of text
(counting each one removed), and read the calendar day a published date names.
"""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from html.parser import HTMLParser

EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
PHONE = re.compile(r"(?<![\w.])(?:\+?1[\s.-]?)?(?:\(\d{3}\)\s?|\d{3}[\s.-])\d{3}[\s.-]\d{4}(?!\d)")
_BLOCKS = {"p", "div", "br", "li", "ul", "ol", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table"}
_TEXT_DAY = re.compile(r"^([A-Z][a-z]{2}) (\d{1,2}), (\d{4})\b")
_ISO_DAY = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?!\d)")
_SLASH_DAY = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")


class _Plain(HTMLParser):
    """Collect the text of a fragment, starting a new line at each block element."""

    def __init__(self) -> None:
        """Start with no text collected."""
        super().__init__(convert_charrefs=True)
        self.pieces: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        if tag in _BLOCKS:
            self.pieces.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
        if tag in _BLOCKS:
            self.pieces.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.pieces.append(data)


def plain_text(markup: str) -> str:
    """Return the text of an HTML fragment with entities decoded and spaces tidied."""
    parser = _Plain()
    parser.feed(markup)
    parser.close()
    lines = [" ".join(line.split()) for line in "".join(parser.pieces).splitlines()]
    return "\n".join(line for line in lines if line)


class Scrubber:
    """Remove email addresses and phone numbers from text, counting what was removed."""

    def __init__(self) -> None:
        """Start with nothing removed."""
        self.removed: Counter[str] = Counter()

    def clean(self, text: str, field: str, *, count: bool = True) -> str:
        """Return ``text`` without emails and phone numbers; count them under ``field``."""
        for kind, pattern in (("email", EMAIL), ("phone", PHONE)):
            text, number = pattern.subn("", text)
            if count and number:
                self.removed[f"{field}: {kind}"] += number
        return text


def text_pair(scrub: Scrubber, field: str, raw: object) -> tuple[str, str]:
    """Return (as published, plain text) for a free-text value, both without emails or phones."""
    if not isinstance(raw, str) or not raw.strip():
        return "", ""
    plain = scrub.clean(plain_text(raw), field)
    return scrub.clean(raw, field, count=False), plain


def day_named(text: object) -> str:
    """Return the calendar day a published date names as ``YYYY-MM-DD``, or an empty string.

    The day is read as written. No time zone is applied.
    """
    if not isinstance(text, str):
        return ""
    value = text.strip()
    try:
        if match := _TEXT_DAY.match(value):
            month, day, year = match.groups()
            parsed = dt.datetime.strptime(f"{month} {day} {year}", "%b %d %Y")
            return parsed.date().isoformat()
        if match := _ISO_DAY.match(value):
            return dt.date(*(int(g) for g in match.groups())).isoformat()
        if match := _SLASH_DAY.match(value):
            month_n, day_n, year_n = (int(g) for g in match.groups())
            return dt.date(year_n, month_n, day_n).isoformat()
    except ValueError:
        return ""
    return ""
