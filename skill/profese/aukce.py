"""Ceny z aukce WoW Forever z Umbral Market (https://umbralmarket.com/forever), ceny u vendora z wow.gg.

python3 aukce.py [--trh normal.horde.eu] <item id> ...  → JSON {id: záznam} na stdout
Trh je <ruleset>.<frakce>.<region>: ruleset normal|pvp|rp|rppvp, frakce alliance|horde|neutral.
Ceny jsou v goldech. Umbral vrací celou aukci dvěma dotazy (scan a denní historie); ukládají se
do mezipaměti (adresář z PROFESE_CACHE, jinak /tmp/profese-cache) na hodinu, víc Blizzard nepublikuje.
Licence Umbralu: kde se ceny ukazují, musí stát viditelný odkaz „Data by Umbral Market“.
Umbral nezná ceny u vendora; ty se jednou stáhnou z wow.gg do recepty/vendor.json (nemění se).
"""
import datetime, gzip, json, os, re, statistics, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

CACHE = os.environ.get("PROFESE_CACHE", "/tmp/profese-cache")
UA = "svedci-hercika-profese/1.0 (Claude Code skill)"
API = "https://umbralmarket.com/api/forever/v1"
VENDOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recepty", "vendor.json")
ZDROJ = "Data by Umbral Market"


def _get(url, soubor, max_vek):
    """JSON z Umbralu, z mezipaměti, když je mladší než max_vek sekund."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, soubor)
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < max_vek:
        return json.load(open(path, encoding="utf-8"))
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    for pokus in range(3):
        try:
            r = urllib.request.urlopen(req, timeout=120)
            raw = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            data = json.loads(raw)
            break
        except Exception:
            if pokus == 2:
                raise
            time.sleep(5)
    json.dump(data, open(path, "w", encoding="utf-8"))
    return data


def dum(trh):
    """normal.horde.eu → (region, set, frakce, house id)."""
    ruleset, frakce, region = trh.split(".")
    for s in _get(f"{API}/houses?region={region}", f"umbral-houses-{region}.json", 24 * 3600)["sets"]:
        if s["ruleset"] == ruleset:
            return region, s["set"], frakce, s["houses"][frakce]
    raise SystemExit(f"trh {trh}: ruleset {ruleset} Umbral nezná")


# --- ceny u vendora (wow.gg, jednou na předmět) ---

def _vendor_wowgg(item_id):
    req = urllib.request.Request(f"https://wow.gg/auction-house/forever/item/{item_id}",
                                 headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) " + UA})
    for pokus in range(3):
        try:
            s = urllib.request.urlopen(req, timeout=60).read().decode("utf-8").replace('\\"', '"')
            break
        except Exception:
            if pokus == 2:
                return None
            time.sleep(2)
    m = re.search(r'"name":"((?:[^"\\]|\\.)*)","quality":"[a-z]+","icon"[^{}]*?"vendorSell":(\d+)[^{}]*?"vendorBuyPrice":(null|\d+)', s)
    if not m:
        return None
    return [json.loads('"%s"' % m.group(1)), int(m.group(2)) / 1e4, None if m.group(3) == "null" else int(m.group(3)) / 1e4]


def vendor(ids):
    """{id: [jméno, vendor_sell, vendor_buy]}; chybějící doplní z wow.gg a uloží do recepty/vendor.json."""
    v = json.load(open(VENDOR, encoding="utf-8")) if os.path.exists(VENDOR) else {}
    chybi = [i for i in ids if str(i) not in v]
    if chybi:
        print(f"ceny u vendora: stahuji {len(chybi)} předmětů z wow.gg", file=sys.stderr)
        with ThreadPoolExecutor(8) as ex:
            for i, z in zip(chybi, ex.map(_vendor_wowgg, chybi)):
                if z:
                    v[str(i)] = z
        json.dump(dict(sorted(v.items(), key=lambda x: int(x[0]))), open(VENDOR, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=0)
    return v


# --- ceny z aukce ---

def ceny(ids, trh="normal.horde.eu"):
    """{str(id): záznam}: jméno, vendor, ceny a prodeje na trhu."""
    ids = sorted({int(x) for x in ids})
    region, sada, frakce, house = dum(trh)
    scan = _get(f"{API}/items?region={region}&set={sada}&faction={frakce}", f"umbral-items-{house}.json", 3600)
    hist = _get(f"{API}/history?region={region}&house={house}", f"umbral-history-{house}.json", 3600)
    f = {k: n for n, k in enumerate(scan["fields"])}
    rows = {r[f["id"]]: r for r in scan["rows"] if r[f["bkey"]] == ""}
    cas = datetime.datetime.fromtimestamp(scan["ts"], datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    vend = vendor(ids)
    g = lambda c: None if c is None else round(c / 1e4, 4)
    out = {}
    for i in ids:
        v = vend.get(str(i))
        r = rows.get(i)
        if not v and not r:
            continue
        z = {"id": i, "name": r[f["name"]] if r else v[0], "vendor_sell": v[1] if v else 0,
             "vendor_buy": v[2] if v else None, "na_aukci": False}
        dny = [d for d in (hist["items"].get(str(i)) or []) if d]
        if r and r[f["minp"]]:
            med = lambda n: g(statistics.median([d[2] for d in dny[-n:]])) if dny else None
            z.update(na_aukci=True, min=g(r[f["minp"]]), median=g(r[f["med"]]), median7d=med(7), median30d=med(30),
                     low30d=g(min(d[0] for d in dny[-30:])) if dny else None, nabidka=r[f["qty"]], cas=cas,
                     prodej_den=r[f["sold_per_day"]])
        out[str(i)] = z
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    trh = "normal.horde.eu"
    if a[:1] == ["--trh"]:
        trh, a = a[1], a[2:]
    json.dump(ceny(a, trh), sys.stdout, ensure_ascii=False, indent=1)
