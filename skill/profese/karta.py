"""Karta cesty profese jako PNG pro sdílení.

uv run --with pillow python3 karta.py cesta.json karta.png
Vstup je výstup cesta.py. HTML vyfotí headless Chrome, Pillow ořízne prázdný okraj.
"""
import html, json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
BARVY = [("#B5D4F4", "#0C447C"), ("#9FE1CB", "#085041"), ("#F5C4B3", "#712B13"), ("#CECBF6", "#3C3489"),
         ("#FAC775", "#633806"), ("#F4C0D1", "#72243E"), ("#C0DD97", "#27500A")]
TRH = {"normal": "Normal", "pvp": "PvP", "rp": "RP", "hardcore": "Hardcore"}
MESICE = "ledna února března dubna května června července srpna září října listopadu prosince".split()

CSS = """
body{margin:0;background:#f1efe8;font-family:'Noto Sans','DejaVu Sans',sans-serif;color:#2c2c2a}
.k{box-sizing:border-box;width:640px;margin:20px;background:#fff;border:1px solid #d3d1c7;border-radius:12px;padding:18px 22px}
h1{font-size:19px;font-weight:600;margin:0}.sub{font-size:13px;color:#5f5e5a;margin:2px 0 0}
.top{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.tag{font-size:12px;padding:4px 10px;border-radius:8px;background:#faeeda;color:#633806;white-space:nowrap}
.m{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:14px 0}
.m div{background:#f1efe8;border-radius:8px;padding:9px 12px}.m p{margin:0;font-size:12px;color:#5f5e5a}
.m b{display:block;font-size:22px;font-weight:600;color:#2c2c2a}.plus{color:#3b6d11!important}.minus{color:#a32d2d!important}
.bar{position:relative;height:24px;border-radius:8px;overflow:hidden;font-size:11px}
.bar div{position:absolute;top:0;height:24px;line-height:24px;box-sizing:border-box;padding:0 4px;text-align:center;
overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.osa{position:relative;height:16px;font-size:11px;color:#888780;margin:3px 0 10px}.osa span{position:absolute;transform:translateX(-50%)}
.osa span:first-child{transform:none}.osa span:last-child{transform:translateX(-100%)}
.sm{display:block;font-size:11px;color:#888780}
table{width:100%;font-size:13px;border-collapse:collapse}th{font-weight:400;color:#5f5e5a;text-align:left;padding:4px 0}
td{border-top:1px solid #e6e4dc;padding:6px 0;vertical-align:top}.r{text-align:right}.z{color:#5f5e5a;font-size:12px}
.ok{color:#3b6d11}.cols{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:14px;font-size:13px}
.cols h2{font-size:13px;font-weight:600;margin:0 0 4px}.cols p{margin:0;color:#5f5e5a;line-height:1.55}
.f{margin:14px 0 0;font-size:11px;color:#888780}
.alt{margin:14px 0 0;background:#f1efe8;border-radius:8px;padding:8px 12px 6px}
.alt h2{font-size:13px;font-weight:600;margin:0 0 2px}.alt table{font-size:12px}.alt td{border-color:#dedbd0;padding:5px 0}
.alt tr.zv td{font-weight:600}.alt .cesta{color:#5f5e5a;padding-left:12px}
"""


def g(x, znam=True):
    s = f"{x:+.1f}" if znam else f"{x:.1f}"
    s = s.replace(".0", "") if abs(x) >= 10 else s
    return s.replace("-", "−").replace(".", ",") + " g"


def cislo(x):
    return "–" if x is None else f"{x:.2f}".replace(".", ",")


def jmeno(slug):
    party = json.load(open(os.path.join(REPO, "party.json"), encoding="utf-8"))
    for p in party.get("players") or []:
        if slug in p.get("chars", []):
            return p["name"]
    return slug.split("-")[0].capitalize()


def datum(iso):
    if not iso:
        return "?"
    d, t = iso[:10].split("-"), iso[11:16]
    return f"{int(d[2])}. {MESICE[int(d[1]) - 1]} {t} UTC"


def karta(c):
    e = html.escape
    rul, frakce, region = (c["trh"].split(".") + ["", "", ""])[:3]
    trh = f"EU {TRH.get(rul, rul)} {frakce.capitalize()}" if region == "eu" else c["trh"]
    vlastni = c["varianta"] != "vše z aukce"
    cls = lambda x: "plus" if x > 0 else "minus"
    if vlastni:
        metriky = [("V hotovosti po prodeji", g(c["hotovost"]), cls(c["hotovost"])),
                   ("Z toho vlastní suroviny", g(c["vlastni_hodnota"], False), ""),
                   (f"{e(c['profese'])} přidá navíc", g(c["cisty"]), cls(c["cisty"]))]
    else:
        metriky = [("Čistě po prodeji", g(c["cisty"]), cls(c["cisty"])),
                   ("Zlata potřeba najednou", g(c["kapital"], False), ""), ("Kusů celkem", f"~{c['kusu']}", "")]
    rozsah = c["do"] - c["od"]
    bar, osa = [], {c["od"]: 0}
    for i, k in enumerate(c["kroky"]):
        bg, fg = BARVY[i % len(BARVY)]
        x, w = (k["od"] - c["od"]) / rozsah * 100, (k["do"] - k["od"]) / rozsah * 100
        popis = e(k["recept"]) if w > 9 else ""
        bar.append(f'<div style="left:{x:.3f}%;width:{w:.3f}%;background:{bg};color:{fg}" title="{e(k["recept"])}">{popis}</div>')
        osa[k["do"]] = (k["do"] - c["od"]) / rozsah * 100
    radky = []
    for i, k in enumerate(c["kroky"]):
        bg, _ = BARVY[i % len(BARVY)]
        zdroj = '<span class="ok">✓ zná</span>' if k["odkud"] == "zná" else \
            f'<span class="z">{e(k["odkud"])}{" " + g(k["plan_g"], False) if k["plan_g"] else ""}</span>'
        med = f'<span class="sm">medián 7 d {cislo(k["median7d"])}</span>' if k.get("median7d") and k["kam"] == "aukce" else \
            f'<span class="sm">{e(k["kam"])}</span>'
        radky.append(f'<tr><td><span style="display:inline-block;width:9px;height:9px;border-radius:2px;background:{bg};'
                     f'margin-right:6px"></span>{k["od"]}–{k["do"]}</td><td>{e(k["recept"])}<span class="sm">{zdroj}</span></td>'
                     f'<td class="r">{k["ks"]}</td><td class="r">{cislo(k["naklad_ks"])}</td>'
                     f'<td class="r">{cislo(k["prodej_ks"])}{med}</td>'
                     f'<td class="r {cls(k["celkem"])}">{g(k["celkem"])}</td></tr>')
    koupit = [n for n in c["nakup"] if not n[3]][:5]
    nakup = "<br>".join(f"{q:,} {e(n)}".replace(",", " ") for n, q, *_ in koupit)
    plany = sum(k["plan_g"] for k in c["kroky"])
    if plany:
        nakup += f"<br>plány a recepty {g(plany, False)}"
    vytezit = [n for n in c["nakup"] if n[3]]
    if vytezit:
        nakup += "<br><b style='font-weight:600;color:#2c2c2a'>Vytěžit</b><br>" + \
                 "<br>".join(f"{q:,} {e(n)}".replace(",", " ") for n, q, *_ in vytezit)
    vaha = lambda v: -int(re.search(r"o (\d+) g$", v).group(1)) if re.search(r"o (\d+) g$", v) else -10**6
    rizika = "<br>".join(e(v) for v in sorted(c["varovani"], key=vaha)[:3]) or "nic zvláštního"
    stitek = f"vlastní: {', '.join(c['vlastni'])}" if vlastni else "varianta: vše z aukce"
    alt = ""
    if c.get("cesty"):
        def popis(useky):
            return " → ".join(f"{e(r)} <span class='z'>{a}–{b}</span>" for r, a, b in useky)
        rows = "".join(
            f'<tr class="{"zv" if x["zvolena"] else ""}"><td class="r">~{x["kusu"]}</td>'
            f'<td class="r {"plus" if x["cisty"] >= 0 else "minus"}">{g(x["cisty"])}</td>'
            f'<td class="r">{g(x["kapital"], False)}</td>'
            f'<td class="cesta">{"▸ " if x["zvolena"] else ""}{popis(x["useky"])}</td></tr>' for x in c["cesty"])
        alt = (f'<div class="alt"><h2>Srovnání cest</h2><table><tr><th class="r" style="width:8%">Kusů</th>'
               f'<th class="r" style="width:13%">{"Přidá navíc" if vlastni else "Čistě"}</th>'
               f'<th class="r" style="width:12%">Najednou</th><th class="cesta">Cesta (▸ je v tabulce nahoře)</th></tr>'
               f'{rows}</table></div>')
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body><div class="k">
<div class="top"><div><h1>{e(jmeno(c["postava"]))} · {e(c["profese"])} {c["od"]} → {c["do"]}</h1>
<p class="sub">{e(c["spec"] or "bez specializace")} · ceny {trh}, {datum(c["ceny_k"])}</p></div>
<span class="tag">{e(stitek)}</span></div>
<div class="m">{"".join(f'<div><p>{a}</p><b class="{k}">{b}</b></div>' for a, b, k in metriky)}</div>
<div class="bar">{"".join(bar)}</div>
<div class="osa">{"".join(f'<span style="left:{x:.3f}%">{s}</span>' for s, x in osa.items())}</div>
<table><tr><th style="width:14%">Skill</th><th>Recept</th><th class="r" style="width:8%">Kusů</th>
<th class="r" style="width:13%">Materiál/ks</th><th class="r" style="width:17%">Prodej/ks</th><th class="r" style="width:13%">Krok</th></tr>{"".join(radky)}</table>
{alt}<div class="cols"><div><h2>Nakoupit</h2><p>{nakup}</p></div><div><h2>Na čem to stojí</h2><p>{rizika}</p></div></div>
<p class="f">Ceny v goldech. Prodej/ks = 95 % nejnižší z ceny teď, mediánu 7 a 30 dní, nejméně vendor; na aukci
nejvýš 2× denní prodej, zbytek vendor.{"" if vlastni else " Zlata najednou = nákup na nejdražší krok, když se každý krok před dalším prodá."}{" Vlastní suroviny jsou v materiálu oceněné cenou na aukci." if vlastni else ""} Kusy jsou průměr (žlutý a zelený recept dá bod jen s pravděpodobností).{f" Cesta nahoře počítá čas: každý kus navíc jako {cislo(c['cas'])} g; srovnání ukazuje cesty, které žádná jiná nepřekoná zároveň v goldech i v kusech." if c.get("cas") else ""} Zdroje: Blizzard API, Wowhead Forever. Data by Umbral Market (umbralmarket.com/forever).</p>
</div></body></html>"""


def hlavicka(c, nadpis, stitek):
    e = html.escape
    rul, frakce, region = (c["trh"].split(".") + ["", "", ""])[:3]
    trh = f"EU {TRH.get(rul, rul)} {frakce.capitalize()}" if region == "eu" else c["trh"]
    return (f'<div class="top"><div><h1>{e(jmeno(c["postava"]))} · {e(nadpis)}</h1>'
            f'<p class="sub">{e(c["spec"] or "bez specializace")} · ceny {trh}, {datum(c["ceny_k"])}</p></div>'
            f'<span class="tag">{e(stitek)}</span></div>')


def karta_zisk(c, top=8):
    e = html.escape
    r = c["recepty"][:top]
    cls = lambda x: "plus" if x > 0 else "minus"
    hned = [x for x in c["recepty"] if x.get("hned")]
    nazev = lambda x: e(x["recept"]) + ("" if x.get("hned") else ' <span class="z">*</span>')
    metriky = [("Nejlepší, co jde hned", f'{g(hned[0]["zisk_den"])}/den' if hned else "–", "plus"),
               ("Top 3 hned dohromady", f'{g(sum(x["zisk_den"] for x in hned[:3]))}/den' if hned else "–", "plus"),
               ("Ziskových receptů", str(len(c["recepty"])), "")]
    radky = []
    for x in r:
        zdroj = '<span class="ok">✓ zná</span>' if x["odkud"] == "zná" else \
            f'<span class="z">{e(x["odkud"])}{" " + g(x["plan_g"], False) if x["plan_g"] else ""}</span>'
        med = f'<span class="sm">medián 7 d {cislo(x["median7d"])}</span>' if x.get("median7d") else ""
        radky.append(f'<tr><td>{nazev(x)}<span class="sm">{zdroj}</span></td>'
                     f'<td class="r">{cislo(x["naklad_ks"])}</td><td class="r">{cislo(x["prodej_ks"])}{med}</td>'
                     f'<td class="r {cls(x["zisk_ks"])}">{g(x["zisk_ks"])[:-2]}</td>'
                     f'<td class="r">{"?" if x["prodej_den"] is None else round(x["prodej_den"])}</td>'
                     f'<td class="r {cls(x["zisk_den"])}">{g(x["zisk_den"])}</td></tr>')
    rizika = "<br>".join(f"<b style='font-weight:600;color:#2c2c2a'>{e(x['recept'])}:</b> {e('; '.join(x['rizika']))}"
                         for x in r[:5] if x["rizika"]) or "nic zvláštního"
    nes = "<br>".join(f"{e(x['recept'])} ({e(x['zdroj'])}, {g(x['zisk_ks'])}/ks)" for x in c["nesehnatelne"][:5])
    dole = (f'<div class="cols"><div><h2>Na čem to stojí</h2><p>{rizika}</p></div>'
            f'<div><h2>Ziskové, ale recept těžko sehnat</h2><p>{nes}</p></div></div>') if nes else \
        f'<div class="cols" style="grid-template-columns:1fr"><div><h2>Na čem to stojí</h2><p>{rizika}</p></div></div>'
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body><div class="k">
{hlavicka(c, f'{c["profese"]} {c["skill"]} na zisk', "co vyrábět na prodej")}
<div class="m">{"".join(f'<div><p>{a}</p><b class="{k}">{b}</b></div>' for a, b, k in metriky)}</div>
<table><tr><th>Recept</th><th class="r" style="width:13%">Materiál/ks</th><th class="r" style="width:17%">Prodej/ks</th>
<th class="r" style="width:11%">Zisk/ks</th><th class="r" style="width:11%">Prodá se/den</th><th class="r" style="width:13%">Zisk/den</th></tr>
{"".join(radky)}</table>
{dole}
<p class="f">* recept od vendora, nahoře se nepočítá, dokud neověříš, že je k mání. Ceny v goldech. Prodej/ks = 95 % nejnižší z ceny teď, mediánu 7 a 30 dní. Zisk/den počítá nejvýš
{c["odbyt_max"]} kusů denně a nejvýš {round(c["odbyt_podil"] * 100)} % denních prodejů trhu; bez údaje o prodejích 1 kus denně.
Suroviny, které postava umí vyrobit (bolty, nitě), jsou za cenu výroby. Zdroje: Blizzard API, Wowhead Forever. Data by Umbral Market (umbralmarket.com/forever).</p>
</div></body></html>"""


def main():
    src, png = sys.argv[1], sys.argv[2]
    c = json.load(open(src, encoding="utf-8"))
    obsah = karta_zisk(c) if c.get("rezim") == "zisk" else karta(c)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "karta.html")
        open(path, "w", encoding="utf-8").write(obsah)
        shot = os.path.join(d, "karta.png")
        subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        "--force-device-scale-factor=2", f"--screenshot={shot}", "--window-size=680,1600",
                        "file://" + path], check=True, capture_output=True)
        try:
            from PIL import Image, ImageChops
            im = Image.open(shot).convert("RGB")
            bg = Image.new("RGB", im.size, im.getpixel((0, im.height - 1)))
            box = ImageChops.difference(im, bg).getbbox()
            if box:
                m = 40  # 20 px okraj ve dvojnásobném rozlišení
                im = im.crop((0, 0, im.width, min(im.height, box[3] + m)))
            im.save(png)
        except ImportError:
            os.replace(shot, png)
            print("Pillow chybí, karta není oříznutá (spusť přes uv run --with pillow).", file=sys.stderr)
    print(png)


if __name__ == "__main__":
    main()
