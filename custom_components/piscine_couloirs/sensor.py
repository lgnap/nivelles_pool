"""Capteurs : couloirs libres maintenant + prochain créneau intéressant."""
from __future__ import annotations

import logging
import os
import threading
from datetime import datetime, timedelta
from typing import Any

import voluptuous as vol

from homeassistant.components.sensor import (
    PLATFORM_SCHEMA as SENSOR_PLATFORM_SCHEMA,
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.util import dt as dt_util, slugify

from .planning import Creneau, Planning, PlanningError

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(minutes=1)

CONF_PLANNING = "planning"
CONF_MIN_COULOIRS = "min_couloirs"
CONF_MIN_DUREE = "min_duree"
CONF_HORIZON = "horizon_jours"
CONF_ABONNE = "abonne"

PLATFORM_SCHEMA = SENSOR_PLATFORM_SCHEMA.extend(
    {
        vol.Optional(CONF_NAME, default="Piscine"): cv.string,
        vol.Optional(CONF_PLANNING, default="piscine_planning.yaml"): cv.string,
        vol.Optional(CONF_MIN_COULOIRS, default=1): vol.All(vol.Coerce(int), vol.Range(min=1)),
        vol.Optional(CONF_MIN_DUREE, default=timedelta(minutes=30)): cv.time_period,
        vol.Optional(CONF_HORIZON, default=7): vol.All(vol.Coerce(int), vol.Range(min=0, max=31)),
        vol.Optional(CONF_ABONNE, default=False): cv.boolean,
    }
)


class SourcePlanning:
    """Relit le YAML dès qu'il change : pas besoin de redémarrer HA.

    Appelée depuis l'exécuteur (I/O bloquante), partagée entre les capteurs.
    """

    def __init__(self, chemin: str) -> None:
        self.chemin = chemin
        self._mtime: float | None = None
        self._planning: Planning | None = None
        self._lock = threading.Lock()

    def obtenir(self) -> Planning:
        with self._lock:
            try:
                mtime = os.stat(self.chemin).st_mtime
            except OSError as err:
                raise PlanningError(f"Planning introuvable : {self.chemin} ({err})") from err
            if mtime != self._mtime:
                self._mtime = mtime  # une seule tentative par version du fichier
                try:
                    self._planning = Planning.charger(self.chemin)
                    _LOGGER.info("Planning chargé depuis %s", self.chemin)
                except PlanningError as err:
                    if self._planning is None:
                        raise
                    _LOGGER.error("%s — la version précédente reste utilisée", err)
            if self._planning is None:
                raise PlanningError(f"Planning invalide : {self.chemin} (voir les logs)")
            return self._planning


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    source = SourcePlanning(hass.config.path(config[CONF_PLANNING]))
    try:
        await hass.async_add_executor_job(source.obtenir)
    except PlanningError as err:
        # Les entités sont créées quand même (indisponibles) : corriger le
        # fichier suffit, elles reviennent à la minute suivante.
        _LOGGER.error("%s", err)

    nom = config[CONF_NAME]
    abonne = config[CONF_ABONNE]
    async_add_entities(
        [
            CouloirsLibresSensor(source, nom, abonne),
            ProchainCreneauSensor(
                source,
                nom,
                abonne,
                config[CONF_MIN_COULOIRS],
                config[CONF_MIN_DUREE],
                config[CONF_HORIZON],
            ),
        ],
        update_before_add=True,
    )


def _resume(c: Creneau) -> dict[str, Any]:
    return {
        "debut": f"{c.debut:%H:%M}",
        "fin": f"{c.fin:%H:%M}",
        "libres": len(c.libres),
        "couloirs": list(c.libres),
        "partiels": list(c.partiels),
        "occupations": list(c.occupations),
    }


class _PiscineSensor(SensorEntity):
    _attr_icon = "mdi:pool"

    def __init__(
        self, source: SourcePlanning, nom: str, abonne: bool, suffixe: str, libelle: str
    ) -> None:
        self._source = source
        self._abonne = abonne
        self._attr_name = f"{nom} {libelle}"
        self._attr_unique_id = f"piscine_couloirs_{slugify(nom)}_{suffixe}"

    def update(self) -> None:  # exécuté dans l'exécuteur par HA
        try:
            planning = self._source.obtenir()
        except PlanningError as err:
            if self._attr_available:
                _LOGGER.error("%s", err)
            self._attr_available = False
            return
        self._attr_available = True
        self._calculer(planning, dt_util.now())

    def _calculer(self, planning: Planning, maintenant: datetime) -> None:
        raise NotImplementedError


class CouloirsLibresSensor(_PiscineSensor):
    """Nombre de couloirs entièrement libres en ce moment (0 si fermé)."""

    _attr_native_unit_of_measurement = "couloirs"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, source: SourcePlanning, nom: str, abonne: bool) -> None:
        super().__init__(source, nom, abonne, "libres", "couloirs libres")

    def _calculer(self, planning: Planning, maintenant: datetime) -> None:
        tz = maintenant.tzinfo
        c = planning.etat(maintenant, self._abonne)
        horaires = planning.horaires(maintenant.date(), tz, self._abonne)
        self._attr_native_value = len(c.libres) if c else 0
        self._attr_extra_state_attributes = {
            "abonne": self._abonne,
            "ouvert": c is not None,
            "entree_possible": c is not None and horaires is not None and maintenant <= horaires[1],
            "ouverture": horaires[0].isoformat() if horaires else None,
            "derniere_entree": horaires[1].isoformat() if horaires else None,
            "fermeture": horaires[2].isoformat() if horaires else None,
            "couloirs_libres": list(c.libres) if c else [],
            "couloirs_partiels": list(c.partiels) if c else [],
            "occupations": list(c.occupations) if c else [],
            "fin_creneau": c.fin.isoformat() if c else None,
            "programme_du_jour": [
                _resume(f) for f in planning.fenetres(maintenant.date(), tz, self._abonne)
            ],
        }


class ProchainCreneauSensor(_PiscineSensor):
    """Début du prochain créneau avec au moins N couloirs libres."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:swim"

    def __init__(
        self,
        source: SourcePlanning,
        nom: str,
        abonne: bool,
        min_couloirs: int,
        min_duree: timedelta,
        horizon: int,
    ) -> None:
        super().__init__(source, nom, abonne, "prochain", "prochain créneau")
        self._min_couloirs = min_couloirs
        self._min_duree = min_duree
        self._horizon = horizon

    def _calculer(self, planning: Planning, maintenant: datetime) -> None:
        c = planning.prochain(
            maintenant, self._min_couloirs, self._min_duree, self._horizon, self._abonne
        )
        attrs: dict[str, Any] = {
            "abonne": self._abonne,
            "min_couloirs": self._min_couloirs,
            "min_duree_minutes": int(self._min_duree.total_seconds() // 60),
        }
        if c is None:
            self._attr_native_value = None
        else:
            self._attr_native_value = c.debut
            attrs |= {
                "fin": c.fin.isoformat(),
                "duree_minutes": int(c.duree.total_seconds() // 60),
                "en_cours": c.debut <= maintenant,
                "nb_couloirs": len(c.libres),
                "couloirs_libres": list(c.libres),
                "occupations": list(c.occupations),
            }
        self._attr_extra_state_attributes = attrs
