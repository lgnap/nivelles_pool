# piscine_couloirs — contexte pour Claude Code

Intégration custom Home Assistant qui indique combien de couloirs de la piscine de
Nivelles (sportsnivelles.be) sont entièrement libres, maintenant et au prochain bon
créneau. Le propriétaire est développeur senior (PHP/Symfony, à l'aise en Python) et
fait tourner Home Assistant Supervised. Réponses et commentaires de code en français.

## État actuel (v0.1.0, prototype fonctionnel)

- `custom_components/piscine_couloirs/planning.py` : modèle + parseur YAML + calcul.
  **Aucune dépendance HA** (seulement PyYAML), testé, utilisable en CLI :
  `python3 custom_components/piscine_couloirs/planning.py piscine_planning.yaml 2026-12-09 [--abonne]`
- `custom_components/piscine_couloirs/sensor.py` : plateforme `sensor` **legacy YAML**
  (`async_setup_platform`), 2 entités : couloirs libres maintenant, prochain créneau
  (timestamp). Polling 1 min, relit le YAML quand son mtime change.
  **Compile mais n'a jamais tourné dans un vrai HA.**
- `piscine_planning.yaml` : planning saison 2026-2027 complet (7 jours), généré depuis
  le PDF puis complété à la main (fériés, abonnés, dernière entrée).
- `tools/extract_pdf.py` : convertit le PDF officiel (vectoriel, export Excel) en YAML
  en lisant les rectangles colorés et les libellés avec PyMuPDF. Résultat vérifié
  visuellement sur mercredi matin et jeudi soir.
- `tests/test_planning.py` : 14 tests pytest sur `planning.py` (tous verts).
- `docs/sources/` : PDF officiel, photo de l'affiche (mercredi), capture des horaires du site.

## Modèle de données (à connaître avant de toucher au code)

- 6 couloirs C1–C6 (lignes de la grille du PDF) × 10 zones Z1–Z10 (colonnes, le long
  du bassin). Un couloir est **libre** s'il n'a aucune réservation, **partiel** si
  seules certaines zones sont prises (inutilisable pour faire des longueurs).
- Les scolaires du matin occupent des zones sur toute la largeur → 0 couloir libre.
  Les cases « Public » ne sont pas des réservations (ignorées).
- Hors réservation, pendant l'ouverture = libre. Les trous entre créneaux du PDF
  (ex. mardi 08:25-08:30) sont donc considérés libres.
- `prochain()` cherche une fenêtre où **les mêmes couloirs** restent libres
  (intersection), d'au moins `min_duree` restante, où l'on peut encore entrer
  (`fermeture - derniere_entree_minutes`). Le début renvoyé reste le vrai début de la
  fenêtre même si elle est en cours (évite un état qui change chaque minute).
- `abonne: true` (config du capteur) utilise `ouverture_abonnes` du jour (jeudi 7h).
- PyYAML lit `14:30` non quoté comme entier sexagésimal (870) : géré dans `_heure`.

## Points ouverts / décisions à confirmer avec l'utilisateur

1. **Règle des 45 min** : interprétée comme « plus d'entrée après fermeture − 45 min ».
   Si c'est « sortir de l'eau à ce moment-là », il faut aussi raccourcir les fenêtres.
2. **L'affiche photographiée (mercredi) diffère du PDF** : créneaux et zones des
   scolaires du matin, aquagym C5-C6 sur l'affiche vs C4-C6 dans le PDF. Le YAML suit
   le PDF. Savoir lequel fait foi.
3. Le dimanche n'a aucune réservation dans le PDF → 6 couloirs libres 8h-18h.
4. Jours fériés repris tels quels du site (aucun lundi de Pâques listé).

## À faire (par priorité)

1. **Tester dans HA** : `pytest-homeassistant-custom-component`, au minimum setup de la
   plateforme, états/attributs, YAML invalide → entités indisponibles puis récupération.
   Vérifier les imports (`PLATFORM_SCHEMA as SENSOR_PLATFORM_SCHEMA`, etc.) contre la
   version HA actuelle.
2. **Config flow (UI)** à la place du YAML legacy : fichier de planning, nom,
   min_couloirs, min_duree, horizon, abonné ; options flow pour les modifier. Garder
   l'import YAML si simple. Passer à un `DataUpdateCoordinator` partagé par les entités
   (aujourd'hui chaque entité relit via `SourcePlanning`).
3. **Basculer abonné à chaud** : entité `switch` ou `select` de l'intégration plutôt
   qu'une option figée (aujourd'hui : déclarer la plateforme deux fois).
4. Mettre à jour à l'heure de changement de créneau plutôt que polling 1 min
   (`async_track_point_in_time`) — optionnel.
5. `translations/fr.json` + `en.json`, `strings.json`, icônes, `device_info` pour
   grouper les entités.
6. Packaging HACS : `hacs.json`, workflow GitHub `hassfest` + `HACS validation`,
   `codeowners`/`documentation` du manifest (URL GitHub actuelle = placeholder).
7. Option : service `piscine_couloirs.recharger` et/ou téléchargement automatique du
   PDF de la saison + extraction (le nom du fichier change chaque saison, à confirmer).
8. Tests pour `tools/extract_pdf.py` sur le PDF de `docs/sources/` (snapshot du YAML).

## Conventions

- Python ≥ 3.12 (HA actuel), type hints, pas de nouvelle dépendance runtime sans raison
  (PyYAML est déjà fourni par HA ; PyMuPDF uniquement pour `tools/`).
- Aucune I/O bloquante dans la boucle d'événements (exécuteur ou coordinator).
- `planning.py` doit rester indépendant de HA et couvert par les tests existants.
- Lancer `python3 -m pytest -q tests` avant de considérer une tâche finie.
