"""Find the lane-schedule PDF link on the pool page. No HA dependency (stdlib only)."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Any
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit

_EXCLUDED = ("ecole", "natation", "stage")


def _fold(value: str) -> str:
    """Lowercase without accents, so "École" matches "ecole"."""
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


@dataclass(frozen=True)
class SourceLink:
    url: str  # absolute
    text: str  # visible link text, whitespace-normalised


class _LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._close()
            self._href = dict(attrs).get("href") or None
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a":
            self._close()

    def _close(self) -> None:
        if self._href is not None:
            self.links.append((self._href, " ".join("".join(self._text).split())))
        self._href = None
        self._text = []

    def close(self) -> None:
        super().close()
        self._close()


def find_schedule_link(html: str, base_url: str) -> SourceLink | None:
    """Return the link to the lane-schedule PDF, or None.

    Candidate: href ending in .pdf (query string ignored) and either "couloir" in the
    link text or file name, or "planning" in the file name without "ecole", "natation"
    or "stage". A link whose text mentions "couloir" wins; otherwise the first one.
    """
    parser = _LinkParser()
    parser.feed(html)
    parser.close()

    candidates: list[tuple[bool, SourceLink]] = []
    for href, text in parser.links:
        path = urlsplit(href.strip()).path
        if not path.lower().endswith(".pdf"):
            continue
        name = _fold(unquote(path.rsplit("/", 1)[-1]))
        text_l = _fold(text)
        in_text = "couloir" in text_l
        if in_text or "couloir" in name or (
            "planning" in name and not any(x in name for x in _EXCLUDED)
        ):
            candidates.append((in_text, SourceLink(urljoin(base_url, href.strip()), text)))
    for in_text, link in candidates:
        if in_text:
            return link
    return candidates[0][1] if candidates else None


def is_outdated(
    source: Any, link_url: str | None, etag: str | None, last_modified: str | None
) -> bool | None:
    """Is the schedule older than the published PDF?

    `source` has `url`, `etag` and `last_modified` attributes (schedule.SourceInfo) or is
    None. Returns None when it cannot be told (no source, or no published link).
    Rules: URL differs -> True; same URL: ETag decides if both are known, else
    Last-Modified if both are known, else False.
    """
    if source is None or not link_url:
        return None
    if source.url and source.url != link_url:
        return True
    if source.etag and etag:
        return source.etag != etag
    if source.last_modified and last_modified:
        return source.last_modified != last_modified
    return False
