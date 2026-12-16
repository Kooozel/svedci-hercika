"""Nejlevnější cesta profese od skillu OD do DO, i s prodejem výrobků.

python3 cesta.py --postava <slug> --profese Blacksmithing [--recepty recepty/Blacksmithing.json]
                 [--od 236] [--do 300] [--vlastni 12359,3860] [--trh normal.horde.eu] [--out cesta.json]

Recepty jsou cache z wowhead.js v recepty/<Profese>.json. Skill a známé recepty bere z Blizzard API (proměnné
BNET_CLIENT_ID a BNET_CLIENT_SECRET), --od přepíše skill z API (API se mění až po odhlášení).
--vlastni: suroviny, které si postava natěží nebo nasbírá. Cesta je oceňuje tím, co by vynesly
na aukci (jinak by vybrala co nejvíc craftů); v hotovosti stojí 0.
Výsledek je JSON pro karta.py a tabulka v markdownu na stdout.
"""
import argparse, datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import aukce, opravy  # noqa: E402

AH_PODIL = 0.95      # aukce si bere 5 %
DNY_PRODEJE = 2      # na aukci počítáme nejvýš 2× denní prodej, zbytek vendor
PREPNUTI = 1.0       # malá penalizace za změnu receptu, ať cesta neskáče po bodech
CAS = 0.3            # výchozí cena času za jeden craft v g; nula = nejlevnější cesta bez ohledu na kusy
SROVNANI = (0, 0.05, 0.1, 0.2, 0.3, 0.5, 1, 2)  # ceny času, pro které karta srovná cesty
MAX_CEST = 4         # nejvýš tolik cest ve srovnání
VAROVANI_G = 10      # pád ceny na 30denní minimum hlásíme, když by krok zdražil aspoň o tolik
ZDROJ = {1: "craft", 2: "drop", 4: "quest", 5: "vendor", 6: "trenér", 16: "rybaření"}


def postava(slug, profese):
    sys.path.insert(0, REPO)
    import build
    party = json.load(open(os.path.join(REPO, "party.json"), encoding="utf-8"))
    t = build.api_token()
    p = build.api_get(t, party["region"], f"/profile/wow/character/{slug}/professions", "profile")
    for g in ("primaries", "secondaries"):
        for pr in p.get(g) or []:
            if pr["profession"]["name"] == profese:
                tiers = pr.get("tiers") or []
                return {"skill": max(x["skill_points"] for x in tiers),
                        "max": max(x["max_skill_points"] for x in tiers),
                        "zna": sorted({r["name"] for x in tiers for r in x.get("known_recipes") or []}),
                        "spec": (party.get("prof_spec") or {}).get(slug)}
    sys.exit(f"{slug} nemá profesi {profese}")


def sance(barvy, uci, s):
    """Pravděpodobnost bodu skillu při craftu na skillu s (oranž 1, žlutá a zelená klesá k šedé)."""
    if s < uci:
        return 0.0
    zluta, seda = barvy[1], barvy[3]
    if s < zluta:
        return 1.0
    if s >= seda:
        return 0.0
    return (seda - s) / (seda - zluta)


def prodejni(c):
    """(cena za kus, kam) — opatrná cena na aukci proti vendorovi."""
    vendor = c.get("vendor_sell") or 0
    ah = [c[k] for k in ("min", "median7d", "median30d") if c.get(k)]
    if ah:
        a = AH_PODIL * min(ah)
        if a > vendor:
            return a, "aukce"
    return vendor, "vendor"


def nakupni(c, vlastni, hotovost=False):
    """Za kolik surovinu sehnat: vendor, aukce, nebo vlastní výroba (mezivýrobek, třeba bolt z látky)."""
    if c["id"] in vlastni:
        return 0.0 if hotovost else prodejni(c)[0]
    moz = [x for x in (c.get("vendor_buy"), c.get("median") or c.get("min"),
                       c.get("craft_hot" if hotovost else "craft")) if x is not None]
    return min(moz) if moz else None


def vyrobci(recepty, zna, skill, ids):
    """Recepty, kterými si postava vyrobí suroviny (bolty, nitě, tyče). Doplní do ids jejich suroviny."""
    out = {}
    for r in recepty:
        if r[5] and r[2] <= skill and (r[1] in zna or (6 in r[6] and r[7] is not None)):
            out.setdefault(r[5][0], r)
    for _ in range(3):
        for i in list(ids):
            if i in out:
                ids.update(x for x, _ in out[i][4])
    return out


def ocen_mezivyrobky(vyr, ceny, vlastni):
    """Kde je vlastní výroba suroviny levnější než nákup, zapíše cenu výroby do ceny[id]."""
    for _ in range(3):
        for pid, r in vyr.items():
            c = ceny.setdefault(str(pid), {"id": pid, "name": r[1], "vendor_sell": 0})
            ks = (r[5][1] + r[5][2]) / 2
            parts = [(ceny.get(str(i)), n) for i, n in r[4]]
            if any(x is None or nakupni(x, vlastni) is None for x, _ in parts):
                continue
            cost = sum(nakupni(x, vlastni) * n for x, n in parts) / ks
            hot = sum(nakupni(x, vlastni, True) * n for x, n in parts) / ks
            bez = [x for x in (c.get("vendor_buy"), c.get("median") or c.get("min")) if x]
            if not bez or cost < min(bez):
                c.update(craft=cost, craft_hot=hot, craft_z=r[1])


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--recepty")
    a.add_argument("--postava", required=True)
    a.add_argument("--profese", required=True)
    a.add_argument("--od", type=int)
    a.add_argument("--do", type=int, default=300)
    a.add_argument("--vlastni", default="")
    a.add_argument("--trh", default="normal.horde.eu")
    a.add_argument("--max-ks", type=float, default=15.0, help="nejvyšší náklad na kus v g (kapitál)")
    a.add_argument("--cas", type=float, default=CAS, help="cena času za jeden craft v g (0 = nejlevnější cesta)")
    a.add_argument("--out", default="cesta.json")
    o = a.parse_args()
    vlastni = {int(x) for x in o.vlastni.split(",") if x}

    soubor = o.recepty or os.path.join(HERE, "recepty", f"{o.profese}.json")
    if not os.path.exists(soubor):
        sys.exit(f"Chybí {soubor}: stáhni recepty přes wowhead.js (SKILL.md, krok 3).")
    data = json.load(open(soubor, encoding="utf-8"))
    stari = (datetime.date.today() - datetime.date.fromisoformat(data["stazeno"])).days
    if stari > 30:
        print(f"POZOR: recepty jsou z {data['stazeno']} ({stari} dní), po patchi Forever je stáhni znovu.",
              file=sys.stderr)
    ch = postava(o.postava, o.profese)
    od = o.od or ch["skill"]
    zna = set(ch["zna"])
    data["recipes"], zmeny = opravy.oprav(data["recipes"], o.profese, zna, od)
    for z in zmeny:
        print("Oprava podle hry:", z, file=sys.stderr)

    ids = set()
    for r in data["recipes"]:
        if r[3][3] <= od or r[2] >= o.do or (r[9] and r[9] != ch["spec"]):
            continue
        ids.update(i for i, _ in r[4])
        if r[5]:
            ids.add(r[5][0])
        if r[8]:
            ids.add(r[8][0])
    vyr = vyrobci(data["recipes"], zna, od, ids)
    ceny = aukce.ceny(ids, o.trh)
    ocen_mezivyrobky(vyr, ceny, vlastni)
    cena = lambda i: ceny.get(str(i))

    kandidati, vynechane = [], []
    cizi_spec = 0
    for rid, jmeno, uci, barvy, sur, vyrobek, zdroj, trener, plan, spec in data["recipes"]:
        if barvy[3] <= od or uci >= o.do:
            continue
        if spec and spec != ch["spec"]:
            cizi_spec += 1
            continue
        duvod = None
        if jmeno in zna:
            odkud, plan_g = "zná", 0.0
        elif 6 in zdroj and trener is not None:
            odkud, plan_g = "trenér", trener / 10000
        elif plan and cena(plan[0]) and cena(plan[0]).get("min"):
            odkud, plan_g = "plán z aukce", cena(plan[0])["min"]
        else:
            kde = (plan or [None, zdroj])[1] or zdroj
            jak = "/".join(ZDROJ.get(z, str(z)) for z in kde) or "neznámý zdroj"
            duvod = f"{jak}{' ' + plan[2] if plan and plan[2] else ''}, plán není na aukci"
        if not duvod and not vyrobek:
            duvod = "Wowhead nezná výrobek"
        naklad = hotovost = 0.0
        if not duvod:
            for i, n in sur:
                c = cena(i)
                p = nakupni(c, vlastni) if c else None
                if p is None:
                    duvod = f"chybí cena {c['name'] if c and c.get('name') else i}"
                    break
                naklad += p * n
                hotovost += nakupni(c, vlastni, True) * n
        if not duvod and naklad > o.max_ks:
            duvod = f"materiál {naklad:.0f} g na kus, víc než --max-ks {o.max_ks:.0f}"
        if duvod:
            vynechane.append({"recept": jmeno, "od": uci, "duvod": duvod})
            continue
        vc = cena(vyrobek[0]) or {"vendor_sell": 0}
        p, kam = prodejni(vc)
        ks_vyrobek = (vyrobek[1] + vyrobek[2]) / 2
        kandidati.append({"id": rid, "recept": jmeno, "uci": uci, "barvy": barvy, "sur": sur, "odkud": odkud,
                          "plan_g": plan_g, "naklad": naklad, "hotovost": hotovost, "prodej": p * ks_vyrobek, "kam": kam,
                          "vyrobek": vyrobek[0], "ks_vyrobek": ks_vyrobek, "prodej_den": vc.get("prodej_den"),
                          "low30d": vc.get("low30d"), "vendor": vc.get("vendor_sell") or 0,
                          "median7d": vc.get("median7d")})

    def cesta_dp(cas):
        INF = float("inf")
        n = len(kandidati)
        best = [INF] * n
        hist = []
        for s in range(od, o.do):
            new, back = [INF] * n, [None] * n
            prev_min = min(range(n), key=lambda j: best[j]) if s > od else None
            for k, c in enumerate(kandidati):
                ch_ = sance(c["barvy"], c["uci"], s)
                if ch_ <= 0:
                    continue
                # Zisk z kusu smí čas vyvážit nejvýš z poloviny: každý kus pak stojí aspoň cas/2,
                # takže zelený recept nevyhraje jen tím, že se vyrábí 20× na bod (to je režim zisk).
                ztrata = c["naklad"] - c["prodej"]
                krok = ((ztrata if cas == 0 else max(ztrata, -cas / 2)) + cas) / ch_
                if s == od:
                    new[k], back[k] = c["plan_g"] + krok, None
                    continue
                stay = best[k]
                sw = best[prev_min] + c["plan_g"] + PREPNUTI if prev_min is not None else INF
                if stay <= sw:
                    new[k], back[k] = stay + krok, k
                else:
                    new[k], back[k] = sw + krok, prev_min
            if min(new) == INF:
                sys.exit(f"Na skillu {s} není žádný použitelný recept.")
            hist.append(back)
            best = new
        k = min(range(n), key=lambda j: best[j])
        trasa = []
        for s in range(o.do - 1, od - 1, -1):
            trasa.append(k)
            k = hist[s - od][k] if hist[s - od][k] is not None else k
        trasa.reverse()

        useky = []
        for i, k in enumerate(trasa):
            s = od + i
            ks = 1 / sance(kandidati[k]["barvy"], kandidati[k]["uci"], s)
            if useky and useky[-1]["k"] == k:
                useky[-1]["do"] = s + 1
                useky[-1]["ks"] += ks
            else:
                useky.append({"k": k, "od": s, "do": s + 1, "ks": ks})
        return useky

    # DP po bodech skillu (stav = recept aktuálního bodu). Kapacitu trhu DP nezná, proto se
    # prodejní cena receptů, které by trh nespolkl, smíchá s vendorem a počítá se znovu.
    # Cena času (cas za craft) odradí od krmení žlutými a zelenými recepty kvůli pár goldům.
    for c in kandidati:
        c["prodej_plny"] = c["prodej"]

    def vyber(cas):
        for c in kandidati:
            c["prodej"] = c["prodej_plny"]
        for _ in range(6):
            useky = cesta_dp(cas)
            zmena = False
            for u in useky:
                c = kandidati[u["k"]]
                if c["kam"] != "aukce":
                    continue
                kusy = u["ks"] * c["ks_vyrobek"]
                cap = DNY_PRODEJE * (c["prodej_den"] or 0)
                if kusy > cap:
                    mix = (cap * c["prodej_plny"] / c["ks_vyrobek"] + (kusy - cap) * c["vendor"]) / kusy * c["ks_vyrobek"]
                    if abs(mix - c["prodej"]) > 0.01:
                        c["prodej"], zmena = mix, True
            if not zmena:
                break
        return useky

    def bilance(useky):
        """(čistě v g, kusů, zlata najednou) pro cestu, stejně jako tabulka níž."""
        cisty = kusu = kapital = 0
        for u in useky:
            c = kandidati[u["k"]]
            ks = round(u["ks"])
            kusy = ks * c["ks_vyrobek"]
            na_ah = min(kusy, DNY_PRODEJE * (c["prodej_den"] or 0)) if c["kam"] == "aukce" else kusy
            trzba = na_ah * c["prodej_plny"] / c["ks_vyrobek"] + (kusy - na_ah) * c["vendor"]
            cisty += trzba - c["naklad"] * ks - c["plan_g"]
            kusu += ks
            kapital = max(kapital, c["hotovost"] * ks + c["plan_g"])
        return cisty, kusu, kapital

    # Srovnání: cesty pro různé ceny času; nechají se jen ty, které žádná jiná nepřekoná
    # zároveň v goldech i v kusech (od nejrychlejší po nejlevnější).
    cesty = {}
    for cas in sorted(set(SROVNANI) | {o.cas}):
        u_ = vyber(cas)
        cisty_, kusu_, kap_ = bilance(u_)
        klic = tuple((x["k"], x["od"]) for x in u_)
        if klic not in cesty:
            cesty[klic] = {"cisty": round(cisty_, 1), "kusu": kusu_, "kapital": round(kap_),
                           "zvolena": False, "useky": [[kandidati[x["k"]]["recept"], x["od"], x["do"]] for x in u_]}
        if cas == o.cas:
            cesty[klic]["zvolena"] = True
    cesty = [c for c in cesty.values() if c["zvolena"] or not any(
        d["cisty"] >= c["cisty"] and d["kusu"] <= c["kusu"] and (d["cisty"], d["kusu"]) != (c["cisty"], c["kusu"])
        for d in cesty.values())]
    cesty.sort(key=lambda c: c["kusu"])
    while len(cesty) > MAX_CEST:  # nejrychlejší, nejlevnější a zvolenou nech, z ostatních vyhoď nejbližší sousedce
        stred = [i for i in range(1, len(cesty) - 1) if not cesty[i]["zvolena"]]
        cesty.pop(min(stred, key=lambda i: cesty[i + 1]["kusu"] - cesty[i - 1]["kusu"]))
    useky = vyber(o.cas)
    nakup, celkem, obrat, varovani = {}, 0.0, 0.0, []
    v_hotovosti = kapital = 0.0
    kroky = []
    for u in useky:
        c = kandidati[u["k"]]
        ks = round(u["ks"])
        kusy = ks * c["ks_vyrobek"]
        trh_max = DNY_PRODEJE * (c["prodej_den"] or 0) if c["kam"] == "aukce" else kusy
        na_ah = min(kusy, trh_max)
        trzba = na_ah * c["prodej_plny"] / c["ks_vyrobek"] + (kusy - na_ah) * c["vendor"]
        cisty = c["naklad"] * ks - trzba + c["plan_g"]
        celkem += cisty
        v_hotovosti += trzba - c["hotovost"] * ks - c["plan_g"]
        obrat += c["hotovost"] * ks + c["plan_g"]
        kapital = max(kapital, c["hotovost"] * ks + c["plan_g"])  # po krocích: koupit, vyrobit, prodat
        for i, nn in c["sur"]:
            nakup[i] = nakup.get(i, 0) + nn * ks
        if c["kam"] == "aukce" and kusy > trh_max + 1:
            varovani.append(f"{c['recept']}: {kusy:.0f} ks, aukce spolkne asi {trh_max:.0f}, zbytek vendorovi")
        if c["kam"] == "aukce" and c["low30d"]:
            dno = max(c["low30d"] * AH_PODIL, c["vendor"])
            ztrata = na_ah * (c["prodej_plny"] / c["ks_vyrobek"] - dno)
            if ztrata >= VAROVANI_G:
                varovani.append(f"{c['recept']}: když cena spadne na 30denní minimum "
                                f"({c['low30d']:.2f} g), krok zdraží o {ztrata:.0f} g".replace(".", ","))
        kroky.append({"od": u["od"], "do": u["do"], "recept": c["recept"], "odkud": c["odkud"],
                      "plan_g": round(c["plan_g"], 2), "ks": ks, "naklad_ks": round(c["naklad"], 2),
                      "prodej_ks": round(c["prodej_plny"], 2), "kam": c["kam"],
                      "cisty_ks": round(c["prodej_plny"] - c["naklad"], 2), "celkem": round(-cisty, 1),
                      "prodej_den": c["prodej_den"], "median7d": c["median7d"],
                      "hotovost_ks": round(c["hotovost"], 2), "suroviny": [[cena(i)["name"], nn] for i, nn in c["sur"]]})

    casy = sorted(c["cas"] for c in ceny.values() if c.get("cas"))
    out = {"postava": o.postava, "profese": o.profese, "spec": ch["spec"], "od": od, "do": o.do,
           "skill_api": ch["skill"], "trh": o.trh, "ceny_k": casy[-1] if casy else None,
           "varianta": "vlastní suroviny" if vlastni else "vše z aukce",
           "vlastni": [cena(i)["name"] for i in vlastni if cena(i)],
           "cisty": round(-celkem, 1), "hotovost": round(v_hotovosti, 1),
           "vlastni_hodnota": round(sum(q * prodejni(cena(i))[0] for i, q in nakup.items() if i in vlastni), 1), "obrat": round(obrat, 0), "kapital": round(kapital, 0), "kusu": sum(x["ks"] for x in kroky),
           "cas": o.cas, "cesty": cesty if len(cesty) > 1 else [],
           "kroky": kroky, "varovani": varovani,
           "nakup": sorted(([cena(i)["name"] + (" (vyrobit)" if nakupni(cena(i), vlastni, True) == cena(i).get("craft_hot") else ""), q, round(q * (nakupni(cena(i), vlastni, True) or 0), 1), i in vlastni, i]
                            for i, q in nakup.items()), key=lambda x: -x[2] - x[1] / 1e6),
           "vynechane": vynechane}
    json.dump(out, open(o.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print(f"{o.postava} · {o.profese} {od}→{o.do} · {out['varianta']} · čistě {out['cisty']:+.1f} g · "
          f"zlata najednou {out['kapital']:.0f} g · ceny {out['ceny_k']}")
    if vlastni:
        print(f"V hotovosti {out['hotovost']:+.1f} g; vlastní suroviny by na aukci vynesly {out['vlastni_hodnota']:.0f} g, "
              f"takže profese přidá {out['cisty']:+.1f} g proti prodeji surovin.")
    print("| Skill | Recept (zdroj) | Náklad/ks | Prodej/ks | Čistě/ks | Kusů | Celkem |\n|---|---|---|---|---|---|---|")
    for x in kroky:
        zdroj = x["odkud"] + (f" {x['plan_g']:.2f} g" if x["plan_g"] else "")
        print(f"| {x['od']}–{x['do']} | {x['recept']} ({zdroj}) | {x['naklad_ks']:.2f} | {x['prodej_ks']:.2f} {x['kam']}"
              f" | {x['cisty_ks']:+.2f} | {x['ks']} | {x['celkem']:+.1f} |")
    for c in out["cesty"]:
        print(f"{'*' if c['zvolena'] else ' '} cesta {c['kusu']:>4} kusů · čistě {c['cisty']:+7.1f} g · najednou "
              f"{c['kapital']:>4} g · " + " → ".join(f"{r} {a}–{b}" for r, a, b in c["useky"]))
    for v in varovani:
        print("POZOR:", v)
    if cizi_spec:
        print(f"Recepty cizí specializace vynechány: {cizi_spec}.")
    print(f"Vynecháno {len(vynechane)} receptů (seznam v {o.out}).")


if __name__ == "__main__":
    main()
