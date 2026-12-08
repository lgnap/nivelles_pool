"""Tests of the pool page link finder (no Home Assistant needed)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "custom_components" / "nivelles_pool"))

from schedule import SourceInfo  # noqa: E402
from source import SourceLink, find_schedule_link, is_outdated  # noqa: E402

BASE = "https://www.sportsnivelles.be/piscine-de-la-dodaine"
FIXTURE = Path(__file__).parent / "fixtures" / "pool_page.html"


def test_fixture_page():
    link = find_schedule_link(FIXTURE.read_text(encoding="utf-8"), BASE)
    assert link == SourceLink(
        "https://www.sportsnivelles.be/images/2026/Planning_occupation_couloir_09_2026.pdf",
        "Horaire des couloirs à partir de septembre 2026",
    )


def _html(href: str, text: str = "Horaire") -> str:
    return f'<p><a href="{href}">{text}</a></p>'


@pytest.mark.parametrize(
    "name",
    [
        "Planning_occupation_2024.pdf",
        "Planning-couloirs_septembre2024.pdf",
        "Planning_Autonmne1.pdf",
        "Planning_Automne2.pdf",
        "2Planning_occupation_2024_2025_2.0.pdf",
        "Planning_occupation_couloirs_sept_dec.pdf",
        "PlanningCouloirsEte2022.pdf",
        "planningCouloirs06032023.pdf",
        "Planning_15mai_juin23.pdf",
    ],
)
def test_historical_names(name: str):
    link = find_schedule_link(_html(f"/images/x/{name}"), BASE)
    assert link is not None
    assert link.url == f"https://www.sportsnivelles.be/images/x/{name}"


@pytest.mark.parametrize(
    "href",
    [
        "/images/pdf/politique_confidentialite_siteInternet.pdf",
        "/images/pdf/ROI-GENERAL-RCA-2019.pdf",
        "/images/pdf/Planning_ecole_de_natation.pdf",
        "/images/pdf/Planning_stages_ete.pdf",
        "/images/2026/Planning_couloir.docx",
        "/page/planning",
    ],
)
def test_negatives(href: str):
    assert find_schedule_link(_html(href, "Autre"), BASE) is None


def test_text_wins_over_file_name_and_order():
    html = (
        _html("/a/Planning_Automne2.pdf", "Autumn")
        + _html("/a/other.pdf", "Horaire des couloirs")
        + _html("/a/Planning_couloirs_2.pdf", "Couloirs bis")
    )
    assert find_schedule_link(html, BASE).url.endswith("/a/other.pdf")


def test_first_when_no_text_match():
    html = _html("/a/Planning_1.pdf") + _html("/a/Planning_2.pdf")
    assert find_schedule_link(html, BASE).url.endswith("Planning_1.pdf")


def test_query_string_case_and_nested_markup():
    html = '<a href="/a/PLANNING_X.PDF?v=3"><span>Horaire des</span> <b>couloirs</b></a>'
    link = find_schedule_link(html, BASE)
    assert link.url == "https://www.sportsnivelles.be/a/PLANNING_X.PDF?v=3"
    assert link.text == "Horaire des couloirs"


def test_no_links():
    assert find_schedule_link("<html></html>", BASE) is None


U = "https://x/a.pdf"


@pytest.mark.parametrize(
    ("src", "url", "etag", "mod", "expected"),
    [
        (None, U, "e", "m", None),
        (SourceInfo(U, "e", "m"), None, "e", "m", None),
        (SourceInfo(U, "e", "m"), "https://x/b.pdf", "e", "m", True),
        (SourceInfo(U, "e", "m"), U, "e", "m", False),
        (SourceInfo(U, "e", "m"), U, "e2", "m", True),
        (SourceInfo(U, "e", "m"), U, "e", "m2", False),  # ETag decides
        (SourceInfo(U, "e", "m"), U, None, "m2", True),  # no remote ETag: Last-Modified
        (SourceInfo(U, None, "m"), U, "e", "m", False),
        (SourceInfo(U, None, "m"), U, "e", "m2", True),
        (SourceInfo(U, None, None), U, "e", "m", False),
        (SourceInfo(None, "e", None), U, "e2", None, True),
    ],
)
def test_is_outdated(src, url, etag, mod, expected):
    assert is_outdated(src, url, etag, mod) is expected


def test_accented_school_file_name_is_excluded():
    html = '<a href="/images/2026/Planning_%C3%89cole_de_nage.pdf">Planning</a>'
    assert find_schedule_link(html, "https://example.org/") is None
