"""Pedagogical scores on a 1–5 scale. City inventory only nudges the city component."""

import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
# Urban, rural, motorway, safety and relevance to a passenger-car learner.
PROFILES = [
    ("21211", "IJ IS"),
    ("32332", "IP IZ"),
    ("31232", "E"),
    ("33233", "V C"),
    ("23132", "B"),
    ("24243", "A"),
    ("45154", "P"),
    ("12121", "A12c A20 A33 A34 C11a C11b B9 B10 B30a B31 IJ16 IZ7a IZ7b"),
    ("22132", "B4 B5 B6 B7 B12 B13 B14 B15 B16 B17 B18 B19 B22a B22b B33 C12a C12b E14 E15"),
    ("24544", "IZ1a IZ1b IZ2a IZ2b IZ3a IZ3b IP18a IP18b IP19 IP29 V9b V9c"),
    ("14532", "IS6a IS6b IS6d IS6e IS6f IS6g IS7a IS7b IS8a IS8b IP9 IP32 E11a E11b"),
    ("25155", "A29 A30 A32a A32b"),
    ("23143", "A31a A31b A31c"),
    (
        "45144",
        "A3 A4 A11 A12b A19 A25 B24a B24b B25 C2a C2b C2c C4a C4b IP4a IP4b IP4c IP11a IP12 IP20a E2b E2c IZ5a IZ5b",
    ),
    ("55444", "A15 B20b B21a V3 V9a V1b"),
    ("44145", "B28 B29 B11 C1 P3"),
    ("55355", "P4 P2 B1 B2 IP6 V7a"),
    ("55555", "B20a V1a"),
    ("55155", "IZ4a IZ4b"),
    ("45155", "P6"),
    ("45444", "V2a"),
    ("35154", "P7 P8 P5"),
    ("42133", "IJ4a IJ4c IJ4d E13 E8a E8b E8c E3a E4 IP13b IP13c V12c V12d V12b V6b"),
    ("14121", "IS19a IS19b IS19c IS20 IS21a IS21b IS21c IS21d"),
]
FOUNDATION = ["P6", "P4", "P2", "B1", "B2", "B20a", "IP6", "V7a", "V1a", "IZ4a", "IZ4b"]
PAIRS = """
P6 P4 P5
P2 P3 P1
P7 P8
B28 B29
B1 B2 B11 B3
B20a C6a IP5 B20b
B13 B14 B15 B16 B17
B21a B21b B22a B22b
B26 B20b B21b
B24a B24b B25
B27 P6
B18 B19
A11 IP6 V7a V7b
A7b IP2 A7a
A4 C1 IP1
A29 A30
A31a A31b A31c
A32a A32b
A13 A14
A1a A1b A2a A2b
A5a A5b
A6a A6b
A12a A12b
A21 IZ3a
A3 P1
C2a IP4b
C2b C3a C4a
C2c C3b C4b
C9a C10a
C5a C15a
IP4b IP4c
IP13d IP13e IP13f
IP11b IP11c IP11d IP11e IP11f IP11g
IP18a IP18b
E3a E3b E4
E8a E8b E8c
E12a E12b
V1a V1b V2a V3
V6a V6b
V7b V8a
V12c V12d
V14 V20 V19
V9b V9c
V12a V12e
A12a A12c A19
A19 IP7 V8a
A9 P7
A10 A3
A15 A22 IP22
A16 A20
A17 A18 A28
A8 A24 A26
A23 A27
A25 IJ4d V11b
A33 A34
B30 B30a B8
B4 B5 B6 B7
B7 B11 B12
B9 B10 B31
B32 C14a E13
B33 B4
B34 IP32 V16
C2d C2e C2f
C4a C4b C4c
IP4a IP4b IP4c
IP3 IP6
IP9 IP24
IP11a IP12 IP13a IP13b IP13c
IP16 IP17 IP19
IP18c IP21 IP20a
IP18b IP29 IP23c
IP28a IP28b IP30
IZ4c IZ4d
E1 E3a E5
E2a E2b E2c E2d E10
E6 A8
E7a E7b
E8d E8e E8b
E9 E13 E14
E11a E11b E11c E11d E11e E11f
E12c E12b
E15 IZ3a
E16 IJ7
E17 B16 B15
V2a V2b V2c
V1a V4
V5 V6a V6b
V8a V8b V8c
V9a V9b V9c
V10a V10b V10c V10d
V10e V10f V10g
V11a V11b
V12b V13
V15 V6b
V17 V18
IJ1 IJ2 IJ3
IJ4a IJ4b IJ4c IJ4d IJ4e
IJ5 IJ6
IJ7 IJ8 IJ9
IJ10 IJ13 IJ16
IJ11a IJ11b IJ12
IJ14a IJ14b IJ14c IJ15
IJ17a IJ17b
IJ18a IJ18b IJ18c
IS1a IS1b IS1c IS1d IS1e IS1f
IS2a IS2b IS2c IS2d IS2e IS2f
IS3a IS3b IS3c IS5
IS4a IS4b IS4c IS5
IS6a IS6b IS6d
IS6e IS6f IS6g IS7a IS7b
IS8a IS8b IS13
IS9a IS9b IS9c IS9d IS9e
IS10a IS10b IS10c IS10d
IS11a IS11b IS11c IS11d
IS12a IS12b IS12c IS12d
IS14 IS15a IS15b
IS16a IS16b IS17
IS18a IS18b
IS19a IS19b IS19c IS20
IS21a IS21b IS21c IS21d
IS22a IS22b IS22c IS22d IS22e IS22f
IS23 IS24a IS24b IS24c
"""
# Separate worked examples from the numeric sample printed in the legal artwork.
PARAMETERS = {
    "B20a": "S číslem 30 je strop 30 km/h, s číslem 50 je to 50 km/h. Za špatného rozhledu můžeš potřebovat jet pomaleji.",
    "B13": "Při údaji 3,5 t by samotná dodávka o okamžité hmotnosti 3,6 t nesměla vjet. Rozhoduje i náklad.",
    "B14": "Při údaji 6 t stačí překročení limitu na jedné nápravě. Průměr ze všech náprav tě neopravňuje k vjezdu.",
    "B15": "Při údaji 2 m neprojížděj s autem širokým přes zrcátka 2,05 m.",
    "B16": "Při údaji 2,2 m je i auto vysoké 2 m s dalším půlmetrem nákladu na střeše příliš vysoké.",
    "B17": "Při údaji 10 m nesmí vjet ani souprava dlouhá 10,5 m. Počítej i náklad.",
    "E5": "Při údaji 3,5 t se pro soupravu s povolenými hmotnostmi 2,5 t a 1,5 t sečtou obě hodnoty. Celkem je to 4 t, i když je přívěs prázdný.",
    "E3a": "Údaj 200 m bez šipek znamená, že místo platnosti je ještě 200 metrů před tebou.",
    "E4": "Údaj 200 m mezi šipkami značí délku úseku 200 metrů.",
    "C6a": "Při hodnotě 40 máš jet aspoň 40 km/h, pokud to podmínky dovolují. V husté koloně můžeš jet pomaleji.",
}


def course(cards):
    profiles = {key: list(map(int, values)) for values, keys in PROFILES for key in keys.split()}
    notes = {}
    for line in (HERE / "sign_notes.txt").read_text().splitlines():
        key, cue, tip, *aliases = line.split("|")
        if key in notes:
            raise ValueError(key)
        notes[key] = {"cue": cue, "tip": tip, "aliases": aliases[0].split(",") if aliases else []}
    linked = defaultdict(dict)
    for question, (key, revision) in json.loads((HERE / "sign_questions.json").read_text()).items():
        linked[key][question] = revision
    urban = json.loads((HERE / "sign_city.json").read_text())
    ids = {c["id"] for c in cards}
    if ids != set(notes) or not set(linked) <= ids:
        raise ValueError(f"Unreviewed codes: {ids ^ set(notes)}")
    pairs = [p.split() for p in PAIRS.strip().splitlines()]
    pairs += [
        [key, key[:-1] + "b"]
        for key in sorted(ids)
        if key.endswith("a")
        and key[:-1] + "b" in ids
        and key.startswith(("C", "IZ", "B", "IP"))
        and key not in ("IP4a", "IP11a", "IP13a", "IP28a")
    ]
    for c in cards:
        key, group = c["id"], c["category"]
        city, rural, motorway, risk, exam = profiles.get(key, profiles[group])
        band = urban.get(key)
        city = (city * 3 + band) / 4 if band else city
        # A local observation cannot demote a critical sign or dominate national teaching.
        exposure = 0.4 * city + 0.35 * rural + 0.25 * motorway
        # Bulletin matches have no group label. They only affect evidence confidence.
        score = round(20 * (0.45 * exposure + 0.35 * risk + 0.20 * exam), 2)
        if key in FOUNDATION:
            score = 100 - FOUNDATION.index(key) * 0.1
        if risk == 5:
            score = max(76, score)
        similar = list(
            dict.fromkeys(i for group_ids in pairs if key in group_ids for i in group_ids if i != key)
        )
        if key in PARAMETERS:
            c["example"] = PARAMETERS[key]
        c.update(
            notes[key],
            related=linked[key],
            similar=similar,
            score=score,
            priority={
                "roads": [city, rural, motorway],
                "risk": risk,
                "exam": exam,
                "cityBand": band,
                "confidence": "střední" if band and linked[key] else "omezená",
                "foundation": key in FOUNDATION,
            },
        )
    cards.sort(key=lambda c: (-c["score"], c["id"]))
    for c in cards:
        c["level"] = 1 + sum(c["score"] < edge for edge in (82, 66, 52, 40))
        if not c["similar"] or not set(c["similar"]) <= ids:
            raise ValueError(f"Check peers of {c['id']}")
    return cards
