"""Tests du module planning (sans Home Assistant)."""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "custom_components" / "piscine_couloirs"))

from planning import Planning, PlanningError  # noqa: E402

TZ = ZoneInfo("Europe/Brussels")
MERCREDI = date(2026, 12, 9)
JEUDI = date(2026, 12, 10)


def dt(d: date, h: int, m: int = 0) -> datetime:
    return datetime(d.year, d.month, d.day, h, m, tzinfo=TZ)


@pytest.fixture(scope="module")
def reel() -> Planning:
    return Planning.charger(str(RACINE / "piscine_planning.yaml"))


def mini(**jour) -> Planning:
    base = {"ouverture": ["08:00", "12:00"], "reservations": []}
    base.update(jour)
    return Planning.depuis_dict(
        {"couloirs": ["C1", "C2", "C3"], "zones": ["Z1", "Z2"], "jours": {"lundi": base}}
    )


# ------------------------------------------------------------------ parsing
@pytest.mark.parametrize("h", ["14:30", "14h30", 870])  # 870 = 14:30 sexagésimal YAML 1.1
def test_formats_heure(h):
    p = mini(reservations=[{"debut": h, "fin": "15:00"}], ouverture=["08:00", "16:00"])
    assert p.jours[0].reservations[0].debut.strftime("%H:%M") == "14:30"


def test_couloir_inconnu():
    with pytest.raises(PlanningError, match="inconnu"):
        mini(reservations=[{"debut": "09:00", "fin": "10:00", "couloirs": ["C9"]}])


def test_fin_avant_debut():
    with pytest.raises(PlanningError, match="avant"):
        mini(reservations=[{"debut": "10:00", "fin": "09:00"}])


def test_planning_reel_valide(reel):
    assert len(reel.jours) == 7
    assert reel.derniere_entree == timedelta(minutes=45)


# ------------------------------------------------------------------- calcul
def test_partiel_vs_libre():
    p = mini(reservations=[{"debut": "09:00", "fin": "10:00", "couloirs": ["C1"], "zones": ["Z1"]},
                           {"debut": "09:00", "fin": "10:00", "couloirs": ["C2"]}])
    c = p.etat(dt(date(2026, 12, 7), 9, 30))
    assert c.libres == ("C3",) and c.partiels == ("C1",)


def test_depuis():
    p = mini(reservations=[{"debut": "09:00", "fin": "10:00", "depuis": "2026-12-14"}])
    assert len(p.etat(dt(date(2026, 12, 7), 9, 30)).libres) == 3
    assert len(p.etat(dt(date(2026, 12, 14), 9, 30)).libres) == 0


def test_mercredi_reel(reel):
    resume = [(f"{c.debut:%H:%M}", f"{c.fin:%H:%M}", len(c.libres)) for c in reel.fenetres(MERCREDI, TZ)]
    assert ("13:30", "14:30", 6) in resume
    assert ("18:30", "20:00", 2) in resume
    assert ("08:30", "12:30", 0) in resume


def test_ferie_ferme(reel):
    assert reel.fenetres(date(2026, 12, 25), TZ) == []
    assert reel.etat(dt(date(2026, 12, 25), 10)) is None


def test_abonne_jeudi(reel):
    assert reel.etat(dt(JEUDI, 7, 30)) is None
    assert len(reel.etat(dt(JEUDI, 7, 30), abonne=True).libres) == 6
    assert reel.prochain(dt(JEUDI, 6), 4, timedelta(minutes=30)).debut == dt(JEUDI, 8)
    assert reel.prochain(dt(JEUDI, 6), 4, timedelta(minutes=30), abonne=True).debut == dt(JEUDI, 7)


def test_derniere_entree(reel):
    # mercredi 20:50 : après la dernière entrée (20:45) → rien avant jeudi
    c = reel.prochain(dt(MERCREDI, 20, 50), 4, timedelta(minutes=10))
    assert c.debut.date() == JEUDI


def test_prochain_memes_couloirs(reel):
    c = reel.prochain(dt(MERCREDI, 12, 45), 3, timedelta(minutes=60))
    # 12:30 C1-C3 (aquagym C4-C6), 13:30 tout libre, 14:30 C2-C5 → C1 perdu, on s'arrête
    assert c.debut == dt(MERCREDI, 12, 30) and c.fin == dt(MERCREDI, 14, 30)
    assert c.libres == ("C1", "C2", "C3")


def test_prochain_en_cours_garde_debut(reel):
    c = reel.prochain(dt(MERCREDI, 13, 50), 6, timedelta(minutes=20))
    assert c.debut == dt(MERCREDI, 13, 30)
