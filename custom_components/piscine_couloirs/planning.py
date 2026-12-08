"""Planning d'occupation des couloirs d'une piscine.

Module autonome (aucune dépendance à Home Assistant, seulement PyYAML) :
il lit un fichier YAML décrivant les réservations et calcule, pour n'importe
quel instant, les couloirs entièrement libres.

Vérifier une transcription en ligne de commande :
    python3 planning.py piscine_planning.yaml 2026-12-09 [--abonne]
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Any, Iterable

import yaml

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_RE_HEURE = re.compile(r"^\s*(\d{1,2})\s*[:hH]\s*(\d{2})?\s*$")


class PlanningError(ValueError):
    """Fichier de planning invalide."""


def _heure(valeur: Any, ctx: str) -> time:
    """Accepte "14:30", "14h30", "8h" et 14:30 non quoté.

    PyYAML (YAML 1.1) lit 14:30 non quoté comme un entier sexagésimal (870).
    """
    if isinstance(valeur, int) and not isinstance(valeur, bool):
        h, m = divmod(valeur, 60)
    else:
        match = _RE_HEURE.match(str(valeur))
        if not match:
            raise PlanningError(f"{ctx} : heure invalide {valeur!r} (attendu 14:30 ou 14h30)")
        h, m = int(match[1]), int(match[2] or 0)
    if not (0 <= h < 24 and 0 <= m < 60):
        raise PlanningError(f"{ctx} : heure hors limites {valeur!r}")
    return time(h, m)


def _date(valeur: Any, ctx: str) -> date:
    if isinstance(valeur, datetime):
        return valeur.date()
    if isinstance(valeur, date):
        return valeur
    try:
        return date.fromisoformat(str(valeur))
    except ValueError as err:
        raise PlanningError(f"{ctx} : date invalide {valeur!r} (attendu AAAA-MM-JJ)") from err


def _noms(valeur: Any, connus: tuple[str, ...], genre: str, ctx: str) -> frozenset[str]:
    """Liste de couloirs/zones ; absente = tous."""
    if valeur is None:
        return frozenset(connus)
    elements = [valeur] if isinstance(valeur, str) else list(valeur)
    inconnus = [str(e) for e in elements if str(e) not in connus]
    if inconnus:
        raise PlanningError(f"{ctx} : {genre}(s) inconnu(s) {inconnus}, connus : {list(connus)}")
    return frozenset(str(e) for e in elements)


@dataclass(frozen=True)
class Reservation:
    nom: str
    debut: time
    fin: time
    couloirs: frozenset[str]
    zones: frozenset[str] | None  # None = toute la longueur du couloir
    depuis: date | None = None
    jusqua: date | None = None

    def active(self, jour: date) -> bool:
        return (self.depuis is None or jour >= self.depuis) and (
            self.jusqua is None or jour <= self.jusqua
        )


@dataclass(frozen=True)
class Jour:
    ouverture: time
    fermeture: time
    reservations: tuple[Reservation, ...]
    ouverture_abonnes: time | None = None  # ouverture anticipée réservée aux abonnés

    def debut(self, abonne: bool) -> time:
        if abonne and self.ouverture_abonnes is not None:
            return self.ouverture_abonnes
        return self.ouverture


@dataclass(frozen=True)
class Creneau:
    debut: datetime
    fin: datetime
    libres: tuple[str, ...]  # couloirs sans aucune réservation
    partiels: tuple[str, ...]  # couloirs dont une partie des zones est prise
    occupations: tuple[str, ...]  # noms des réservations actives

    @property
    def duree(self) -> timedelta:
        return self.fin - self.debut


@dataclass(frozen=True, eq=False)
class Planning:
    couloirs: tuple[str, ...]
    zones: tuple[str, ...]
    jours: dict[int, Jour]
    fermetures: frozenset[date]
    derniere_entree: timedelta = timedelta(0)  # accès au bassin interdit X min avant fermeture

    # ------------------------------------------------------------------ parse
    @classmethod
    def charger(cls, chemin: str) -> Planning:
        try:
            with open(chemin, encoding="utf-8") as fichier:
                data = yaml.safe_load(fichier)
        except OSError as err:
            raise PlanningError(f"Lecture impossible de {chemin} : {err}") from err
        except yaml.YAMLError as err:
            raise PlanningError(f"YAML invalide dans {chemin} : {err}") from err
        return cls.depuis_dict(data)

    @classmethod
    def depuis_dict(cls, data: Any) -> Planning:
        if not isinstance(data, dict):
            raise PlanningError("Le planning doit être un dictionnaire YAML")
        couloirs = tuple(str(c) for c in data.get("couloirs") or ())
        if not couloirs:
            raise PlanningError("'couloirs' est obligatoire (ex. [C1, C2, ...])")
        zones = tuple(str(z) for z in data.get("zones") or ())
        fermetures = frozenset(_date(d, "fermetures") for d in data.get("fermetures") or ())
        try:
            derniere = timedelta(minutes=int(data.get("derniere_entree_minutes") or 0))
        except (TypeError, ValueError) as err:
            raise PlanningError("'derniere_entree_minutes' doit être un nombre de minutes") from err

        jours: dict[int, Jour] = {}
        for nom, contenu in (data.get("jours") or {}).items():
            cle = str(nom).strip().lower()
            if cle not in JOURS:
                raise PlanningError(f"Jour inconnu : {nom!r} (attendu {', '.join(JOURS)})")
            jours[JOURS.index(cle)] = cls._jour(cle, contenu or {}, couloirs, zones)
        return cls(couloirs, zones, jours, fermetures, derniere)

    @staticmethod
    def _jour(nom: str, contenu: dict, couloirs: tuple[str, ...], zones: tuple[str, ...]) -> Jour:
        ouv = contenu.get("ouverture")
        if not isinstance(ouv, (list, tuple)) or len(ouv) != 2:
            raise PlanningError(f"{nom} : 'ouverture' doit être [début, fin]")
        ouverture, fermeture = _heure(ouv[0], f"{nom}.ouverture"), _heure(ouv[1], f"{nom}.ouverture")
        if fermeture <= ouverture:
            raise PlanningError(f"{nom} : fermeture avant ouverture")
        ouverture_abonnes = None
        if contenu.get("ouverture_abonnes") is not None:
            ouverture_abonnes = _heure(contenu["ouverture_abonnes"], f"{nom}.ouverture_abonnes")
            if ouverture_abonnes >= ouverture:
                raise PlanningError(f"{nom} : 'ouverture_abonnes' doit précéder l'ouverture")

        resas = []
        for i, r in enumerate(contenu.get("reservations") or (), 1):
            ctx = f"{nom}, réservation n°{i}"
            if not isinstance(r, dict):
                raise PlanningError(f"{ctx} : doit être un dictionnaire")
            debut, fin = _heure(r.get("debut"), ctx), _heure(r.get("fin"), ctx)
            if fin <= debut:
                raise PlanningError(f"{ctx} : fin ({fin:%H:%M}) avant début ({debut:%H:%M})")
            r_zones = None
            if r.get("zones") is not None:
                if not zones:
                    raise PlanningError(f"{ctx} : 'zones' utilisé mais aucune zone déclarée")
                r_zones = _noms(r["zones"], zones, "zone", ctx)
                if r_zones == frozenset(zones):
                    r_zones = None
            resas.append(
                Reservation(
                    nom=str(r.get("nom") or "Réservé"),
                    debut=debut,
                    fin=fin,
                    couloirs=_noms(r.get("couloirs"), couloirs, "couloir", ctx),
                    zones=r_zones,
                    depuis=_date(r["depuis"], ctx) if r.get("depuis") else None,
                    jusqua=_date(r["jusqua"], ctx) if r.get("jusqua") else None,
                )
            )
        return Jour(ouverture, fermeture, tuple(resas), ouverture_abonnes)

    # ----------------------------------------------------------------- calcul
    def horaires(
        self, jour: date, tz: tzinfo | None = None, abonne: bool = False
    ) -> tuple[datetime, datetime, datetime] | None:
        """(ouverture, dernière entrée, fermeture) du jour, ou None si fermé."""
        j = self.jours.get(jour.weekday())
        if j is None or jour in self.fermetures:
            return None
        fermeture = datetime.combine(jour, j.fermeture, tz)
        return datetime.combine(jour, j.debut(abonne), tz), fermeture - self.derniere_entree, fermeture

    def creneaux(self, jour: date, tz: tzinfo | None = None, abonne: bool = False) -> list[Creneau]:
        """Découpage brut de la journée à chaque début/fin de réservation."""
        j = self.jours.get(jour.weekday())
        if j is None or jour in self.fermetures:
            return []
        ouverture = j.debut(abonne)
        resas = [r for r in j.reservations if r.active(jour)]
        bornes = {ouverture, j.fermeture}
        for r in resas:
            bornes.update(t for t in (r.debut, r.fin) if ouverture < t < j.fermeture)
        bornes_triees = sorted(bornes)

        resultat = []
        for a, b in zip(bornes_triees, bornes_triees[1:]):
            actives = [r for r in resas if r.debut < b and r.fin > a]
            pris: set[str] = set()
            partiels: set[str] = set()
            for r in actives:
                (pris if r.zones is None else partiels).update(r.couloirs)
            partiels -= pris
            resultat.append(
                Creneau(
                    debut=datetime.combine(jour, a, tz),
                    fin=datetime.combine(jour, b, tz),
                    libres=tuple(c for c in self.couloirs if c not in pris and c not in partiels),
                    partiels=tuple(c for c in self.couloirs if c in partiels),
                    occupations=tuple(dict.fromkeys(r.nom for r in actives)),
                )
            )
        return resultat

    def fenetres(self, jour: date, tz: tzinfo | None = None, abonne: bool = False) -> list[Creneau]:
        """Créneaux consécutifs identiques fusionnés (pour l'affichage)."""
        fusion: list[Creneau] = []
        for c in self.creneaux(jour, tz, abonne):
            p = fusion[-1] if fusion else None
            if p and (p.libres, p.partiels, p.occupations) == (c.libres, c.partiels, c.occupations):
                fusion[-1] = Creneau(p.debut, c.fin, p.libres, p.partiels, p.occupations)
            else:
                fusion.append(c)
        return fusion

    def etat(self, maintenant: datetime, abonne: bool = False) -> Creneau | None:
        """Fenêtre en cours, ou None si la piscine est fermée."""
        for c in self.fenetres(maintenant.date(), maintenant.tzinfo, abonne):
            if c.debut <= maintenant < c.fin:
                return c
        return None

    def prochain(
        self,
        maintenant: datetime,
        min_couloirs: int = 1,
        min_duree: timedelta = timedelta(minutes=30),
        horizon_jours: int = 7,
        abonne: bool = False,
    ) -> Creneau | None:
        """Première fenêtre (en cours ou future) où au moins `min_couloirs`
        restent libres, les mêmes couloirs, pendant au moins `min_duree` (temps
        restant si elle est déjà commencée), et où l'on peut encore entrer
        (avant la dernière entrée)."""
        for decalage in range(horizon_jours + 1):
            jour = maintenant.date() + timedelta(days=decalage)
            horaires = self.horaires(jour, maintenant.tzinfo, abonne)
            if horaires is None:
                continue
            derniere_entree = horaires[1]
            liste = [c for c in self.creneaux(jour, maintenant.tzinfo, abonne) if c.fin > maintenant]
            i = 0
            while i < len(liste):
                commun = set(liste[i].libres)
                if len(commun) < min_couloirs:
                    i += 1
                    continue
                j = i
                while (
                    j + 1 < len(liste)
                    and liste[j + 1].debut == liste[j].fin
                    and len(commun & set(liste[j + 1].libres)) >= min_couloirs
                ):
                    j += 1
                    commun &= set(liste[j].libres)
                debut, fin = liste[i].debut, liste[j].fin
                entree = max(debut, maintenant)
                if entree <= derniere_entree and fin - entree >= min_duree:
                    return Creneau(
                        debut=debut,
                        fin=fin,
                        libres=tuple(c for c in self.couloirs if c in commun),
                        partiels=(),
                        occupations=tuple(
                            dict.fromkeys(o for c in liste[i : j + 1] for o in c.occupations)
                        ),
                    )
                i = j + 1
        return None


def _main(argv: list[str]) -> int:
    abonne = "--abonne" in argv
    argv = [a for a in argv if a != "--abonne"]
    if not 2 <= len(argv) <= 3:
        print(f"Usage : {argv[0]} planning.yaml [AAAA-MM-JJ] [--abonne]", file=sys.stderr)
        return 2
    try:
        planning = Planning.charger(argv[1])
    except PlanningError as err:
        print(f"Erreur : {err}", file=sys.stderr)
        return 1
    jour = date.fromisoformat(argv[2]) if len(argv) == 3 else date.today()
    tz = datetime.now().astimezone().tzinfo
    horaires = planning.horaires(jour, tz, abonne)
    entete = f"{JOURS[jour.weekday()].capitalize()} {jour}" + (" (abonné)" if abonne else "")
    if horaires:
        entete += f" — ouvert {horaires[0]:%H:%M}-{horaires[2]:%H:%M}, dernière entrée {horaires[1]:%H:%M}"
    print(entete)
    fenetres = planning.fenetres(jour, tz, abonne)
    if not fenetres:
        print("  fermé (ou jour absent du planning)")
    for c in fenetres:
        partiels = f" (+ partiels : {','.join(c.partiels)})" if c.partiels else ""
        occ = " / ".join(c.occupations) or "—"
        print(
            f"  {c.debut:%H:%M}-{c.fin:%H:%M}  {len(c.libres)} libre(s) "
            f"{','.join(c.libres) or '-':<18}{partiels:<22} {occ}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
