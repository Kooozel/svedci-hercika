"""Co vyrábět na zisk: recepty, které postava umí nebo sežene, seřazené podle zisku za den.

python3 zisk.py --postava <slug> --profese Tailoring [--skill 232] [--vlastni id,id] [--trh normal.horde.eu]
                [--out zisk.json]
Recepty z recepty/<Profese>.json, skill a známé recepty z Blizzard API, ceny z Umbral Market (aukce.py).
Zisk za den = zisk za kus × odbyt; odbyt je nejvýš ODBYT_MAX kusů denně a nejvýš ODBYT_PODIL trhu,
protože prodávají i ostatní. Výsledek je JSON pro karta.py a tabulka v markdownu na stdout.
"""
import argparse, datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import aukce, opravy  # noqa: E402
from cesta import postava, prodejni, nakupni, vyrobci, ocen_mezivyrobky, ZDROJ, AH_PODIL  # noqa: E402

ODBYT_MAX = 20       # kusů denně, víc jeden hráč rozumně nevyrobí ani neprodá
ODBYT_PODIL = 0.25   # nejvýš čtvrtina denních prodejů celého trhu
PRESYCENO = 3        # nabídka větší než 3× denní prodej = přeplněný trh
# Recepty s cooldownem: kolikrát za den jdou vyrobit. Hodnoty z Classicu, ve Forever neověřené.
COOLDOWN_DNI = {"Mooncloth": 4, "Transmute: Arcanite": 2, "Salt Shaker": 3}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--postava", required=True)
    a.add_argument("--profese", required=True)
    a.add_argument("--skill", type=int)
    a.add_argument("--recepty")
    a.add_argument("--vlastni", default="")
    a.add_argument("--trh", default="normal.horde.eu")
    a.add_argument("--out", default="zisk.json")
    o = a.parse_args()
    vlastni = {int(x) for x in o.vlastni.split(",") if x}

    soubor = o.recepty or os.path.join(HERE, "recepty", f"{o.profese}.json")
    if not os.path.exists(soubor):
        sys.exit(f"Chybí {soubor}: stáhni recepty přes wowhead.js (SKILL.md, krok 3).")
    data = json.load(open(soubor, encoding="utf-8"))
    if (datetime.date.today() - datetime.date.fromisoformat(data["stazeno"])).days > 30:
        print(f"POZOR: recepty jsou z {data['stazeno']}, po patchi Forever je stáhni znovu.", file=sys.stderr)
    ch = postava(o.postava, o.profese)
    skill = o.skill or ch["skill"]
    zna = set(ch["zna"])
    data["recipes"], zmeny = opravy.oprav(data["recipes"], o.profese, zna, skill)
    for z in zmeny:
        print("Oprava podle hry:", z, file=sys.stderr)

    recepty = [r for r in data["recipes"] if r[2] <= skill and r[5] and not (r[9] and r[9] != ch["spec"])]
    ids = set()
    for r in recepty:
        ids.update(i for i, _ in r[4])
        ids.add(r[5][0])
        if r[8]:
            ids.add(r[8][0])
    vyr = vyrobci(data["recipes"], zna, skill, ids)
    ceny = aukce.ceny(ids, o.trh)
    ocen_mezivyrobky(vyr, ceny, vlastni)
    cena = lambda i: ceny.get(str(i))

    radky, nesehnatelne = [], []
    for rid, jmeno, uci, barvy, sur, vyrobek, zdroj, trener, plan, spec in recepty:
        vc = cena(vyrobek[0])
        if not vc or not vc.get("na_aukci"):
            continue
        prodej_den = vc.get("prodej_den")
        naklad, chybi = 0.0, None
        for i, n in sur:
            c = cena(i)
            p = nakupni(c, vlastni) if c else None
            if p is None:
                chybi = i
                break
            naklad += p * n
        if chybi:
            continue
        ks_vyrobek = (vyrobek[1] + vyrobek[2]) / 2
        p, kam = prodejni(vc)
        zisk_ks = p * ks_vyrobek - naklad
        if zisk_ks <= 0.05 or kam != "aukce":
            continue
        if jmeno in zna:
            odkud, plan_g = "zná", 0.0
        elif 6 in zdroj and trener is not None:
            odkud, plan_g = "trenér", trener / 10000
        elif plan and cena(plan[0]) and cena(plan[0]).get("min"):
            odkud, plan_g = "plán z aukce", cena(plan[0])["min"]
        elif plan and 5 in plan[1]:
            odkud, plan_g = f"vendor {plan[2] or '?'}", None
        else:
            kde = (plan or [None, zdroj])[1] or zdroj
            nesehnatelne.append({"recept": jmeno, "zisk_ks": round(zisk_ks, 2),
                                 "zdroj": "/".join(ZDROJ.get(z, str(z)) for z in kde) or "?"})
            continue
        # bez údaje o prodejích (TSM ho u vzácných kusů nemá) počítáme s 1 kusem denně
        odbyt = (min(ODBYT_MAX, ODBYT_PODIL * prodej_den) if prodej_den else 1) / ks_vyrobek
        if jmeno in COOLDOWN_DNI:
            odbyt = min(odbyt, 1 / COOLDOWN_DNI[jmeno])
        zisk_den = zisk_ks * odbyt
        rizika = []
        if not prodej_den:
            rizika.append("prodeje za den neznámé")
        elif vc.get("nabidka") and vc["nabidka"] > PRESYCENO * prodej_den:
            rizika.append(f"přeplněný trh: {vc['nabidka']} v nabídce, prodá se {prodej_den:.0f}/den")
        if vc.get("low30d") and vc["low30d"] * AH_PODIL * ks_vyrobek < naklad:
            rizika.append(f"při 30denním minimu {vc['low30d']:.2f} g prodělá".replace(".", ","))
        if vc.get("min") and vc.get("median30d") and vc["min"] > 1.5 * vc["median30d"]:
            rizika.append(f"cena teď nad 30denním mediánem ({vc['median30d']:.2f} g)".replace(".", ","))
        if plan_g is None:
            rizika.append("recept od vendora, ověř zónu a reputaci")
        if jmeno in COOLDOWN_DNI:
            rizika.append(f"cooldown {COOLDOWN_DNI[jmeno]} dny (podle Classicu)")
        radky.append({"recept": jmeno, "uci": uci, "odkud": odkud, "hned": plan_g is not None,
                      "plan_g": None if plan_g is None else round(plan_g, 2),
                      "naklad_ks": round(naklad, 2), "prodej_ks": round(p * ks_vyrobek, 2),
                      "median7d": vc.get("median7d"), "zisk_ks": round(zisk_ks, 2),
                      "prodej_den": round(prodej_den, 1) if prodej_den else None,
                      "mezivyrobky": sorted({cena(i)["craft_z"] for i, _ in sur
                                             if cena(i).get("craft") is not None and nakupni(cena(i), vlastni) == cena(i)["craft"]}), "nabidka": vc.get("nabidka"),
                      "odbyt": round(odbyt, 1), "zisk_den": round(zisk_den, 2),
                      "splatnost_dni": round(plan_g / zisk_den, 1) if plan_g and zisk_den else None,
                      "rizika": rizika, "suroviny": [[cena(i)["name"], n] for i, n in sur]})
    radky.sort(key=lambda r: -r["zisk_den"])
    nesehnatelne.sort(key=lambda r: -r["zisk_ks"])

    casy = sorted(c["cas"] for c in ceny.values() if c.get("cas"))
    out = {"rezim": "zisk", "postava": o.postava, "profese": o.profese, "spec": ch["spec"], "skill": skill,
           "trh": o.trh, "ceny_k": casy[-1] if casy else None,
           "vlastni": [cena(i)["name"] for i in vlastni if cena(i)],
           "odbyt_max": ODBYT_MAX, "odbyt_podil": ODBYT_PODIL, "recepty": radky,
           "nesehnatelne": nesehnatelne[:10]}
    json.dump(out, open(o.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"{o.postava} · {o.profese} {skill} · na zisk · ceny {out['ceny_k']} · ziskových receptů {len(radky)}")
    print("| Recept (zdroj) | Materiál/ks | Prodej/ks | Zisk/ks | Prodá se/den | Zisk/den | Rizika |\n|---|---|---|---|---|---|---|")
    for r in radky[:15]:
        zdroj = r["odkud"] + (f" {r['plan_g']:.2f} g" if r["plan_g"] else "")
        print(f"| {r['recept']} ({zdroj}) | {r['naklad_ks']:.2f} | {r['prodej_ks']:.2f} | {r['zisk_ks']:+.2f} "
              f"| {r['prodej_den'] or '?'} | {r['zisk_den']:+.2f} | {'; '.join(r['rizika'])} |")
    if nesehnatelne:
        print("Ziskové, ale recept není k mání (drop, quest):",
              ", ".join(f"{r['recept']} ({r['zdroj']}, {r['zisk_ks']:+.2f}/ks)" for r in nesehnatelne[:6]))


if __name__ == "__main__":
    main()
