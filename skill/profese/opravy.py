"""Opravy prahů receptů z Wowheadu podle hry.

Wowhead má u některých receptů ve Forever staré nebo neúplné prahy (hlavně recepty z questů,
barvy začínají nulou). Dvě opravy:
1. Známý recept má práh učení nejvýš aktuální skill (recept se nedá naučit nad skill).
2. Pozorování ze hry v recepty/pozorovani.json: barva receptu na daném skillu. Prahy se posunou
   co nejméně, aby barva seděla.
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
BARVA = {"oranžová": 0, "žlutá": 1, "zelená": 2, "šedá": 3}


def pozorovani(profese):
    path = os.path.join(HERE, "recepty", "pozorovani.json")
    if not os.path.exists(path):
        return []
    return [p for p in json.load(open(path, encoding="utf-8")) if p["profese"] == profese]


def _sedni(uci, b, s, barva):
    """Posune práh učení a barvy [oranž, žlutá, zelená, šedá] tak, aby na skillu s byla barva."""
    b = list(b)
    i = BARVA[barva]
    uci = min(uci, s)
    # začátek pozorované barvy nejvýš s (oranž začíná prahem učení)
    if i > 0 and b[i] > s:
        b[i] = s
    # další barva začíná až za s
    if i < 3 and b[i + 1] <= s:
        posun = s + 1 - b[i + 1]
        for j in range(i + 1, 4):
            b[j] += posun
    for j in range(1, 4):  # prahy musí jít po sobě
        b[j] = max(b[j], b[j - 1] if j > 1 else 0)
    return uci, b


def oprav(recipes, profese, zna, skill):
    """Vrátí (opravené recepty, seznam změn pro výpis)."""
    poz = {}
    for p in pozorovani(profese):
        poz.setdefault(p["recept"], []).append(p)
    out, zmeny = [], []
    for r in recipes:
        r = list(r)
        jmeno, uci, b = r[1], r[2], r[3]
        nove_uci, nove_b = uci, list(b)
        if jmeno in zna and uci > skill:
            nove_uci = skill
        for p in sorted(poz.get(jmeno, []), key=lambda p: p["skill"]):
            nove_uci, nove_b = _sedni(nove_uci, nove_b, p["skill"], p["barva"])
        if (nove_uci, nove_b) != (uci, list(b)):
            zmeny.append(f"{jmeno}: učí se od {uci}→{nove_uci}, barvy {b}→{nove_b}")
            r[2], r[3] = nove_uci, nove_b
        out.append(r)
    return out, zmeny
