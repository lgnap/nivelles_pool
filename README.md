# piscine_couloirs — couloirs libres dans Home Assistant

## Installation

1. Copier `custom_components/piscine_couloirs/` dans `/config/custom_components/`.
2. Copier `piscine_planning.yaml` dans `/config/` et compléter les autres jours.
3. Dans `configuration.yaml` :

```yaml
sensor:
  - platform: piscine_couloirs
    name: Piscine
    planning: piscine_planning.yaml   # relatif à /config (ou chemin absolu)
    min_couloirs: 4                   # pour le capteur "prochain créneau"
    min_duree: "00:45:00"
    horizon_jours: 7
    abonne: false                     # true = créneaux réservés aux abonnés inclus
```

Pour suivre les deux cas, déclare la plateforme deux fois avec des noms différents
(ex. `name: Piscine` et `name: Piscine abonné` avec `abonne: true`).

4. Redémarrer HA une fois. Ensuite, toute modification du YAML est prise en compte
   à la minute suivante. Un YAML cassé garde la version précédente et logge l'erreur.

## Entités

| Entité | État | Attributs utiles |
|---|---|---|
| `sensor.piscine_couloirs_libres` | nb de couloirs entièrement libres (0 si fermé) | `abonne`, `ouvert`, `entree_possible`, `ouverture`, `derniere_entree`, `fermeture`, `couloirs_libres`, `couloirs_partiels`, `occupations`, `fin_creneau`, `programme_du_jour` |
| `sensor.piscine_prochain_creneau` | timestamp du début du prochain créneau ≥ `min_couloirs` pendant ≥ `min_duree` | `fin`, `duree_minutes`, `en_cours`, `couloirs_libres`, `occupations` |

Le prochain créneau garde les **mêmes** couloirs libres sur toute sa durée.

## Vérifier une transcription

```bash
python3 custom_components/piscine_couloirs/planning.py piscine_planning.yaml 2026-12-09 [--abonne]
```

Dans le YAML : `fermetures` (jours fériés), `derniere_entree_minutes` (accès interdit X min
avant la fermeture : aucun créneau proposé après) et, par jour, `ouverture_abonnes`
(ouverture anticipée réservée aux abonnés, ex. jeudi 7h).

## Exemples

Carte Markdown du programme du jour :

```yaml
type: markdown
content: >
  {% for c in state_attr('sensor.piscine_couloirs_libres', 'programme_du_jour') or [] %}
  **{{ c.debut }}–{{ c.fin }}** : {{ c.libres }} libre(s){% if c.occupations %} — {{ c.occupations | join(', ') }}{% endif %}
  {% endfor %}
```

Notification une heure avant un bon créneau :

```yaml
automation:
  - alias: Piscine - bon créneau dans 1h
    triggers:
      - trigger: time
        at:
          entity_id: sensor.piscine_prochain_creneau
          offset: "-01:00:00"
    actions:
      - action: notify.notify
        data:
          message: >
            Piscine à {{ as_timestamp(states('sensor.piscine_prochain_creneau')) | timestamp_custom('%H:%M') }} :
            {{ state_attr('sensor.piscine_prochain_creneau', 'nb_couloirs') }} couloirs libres
            pendant {{ state_attr('sensor.piscine_prochain_creneau', 'duree_minutes') }} min.
```

## Régénérer le planning depuis le PDF officiel

Le planning de la saison est un PDF vectoriel sur sportsnivelles.be. Pour le convertir :

```bash
pip install pymupdf
python3 tools/extract_pdf.py Planning_occupation_couloir_09_2026.pdf > piscine_planning.yaml
```

Le script lit les rectangles colorés et les libellés du PDF (bleu sans texte = scolaires).
Les anomalies sont signalées sur stderr. Relancer ensuite la commande de vérification ci-dessus.
