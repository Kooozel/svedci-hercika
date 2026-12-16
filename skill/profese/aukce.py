"""Ceny z aukce WoW Forever ze stránek předmětů na wow.gg.

python3 aukce.py [--trh normal.horde.eu] <item id> ...  → JSON {id: záznam} na stdout
Ceny jsou v goldech. Stránka má ~1,7 MB, proto se stahuje paralelně a ukládá do mezipaměti
(adresář z proměnné PROFESE_CACHE, jinak /tmp/profese-cache) na 3 hodiny.
"""
import json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

CACHE = os.environ.get("PROFESE_CACHE", "/tmp/profese-cache")
UA = "Mozilla/5.0 (X11; Linux x86_64) svedci-hercika/profese"


def _html(item_id):
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f"{item_id}.html")
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < 3 * 3600:
        return open(path, encoding="utf-8").read()
    req = urllib.request.Request(f"https://wow.gg/auction-house/forever/item/{item_id}", headers={"User-Agent": UA})
    for pokus in range(3):
        try:
            html = urllib.request.urlopen(req, timeout=60).read().decode("utf-8")
            break
        except Exception:
            if pokus == 2:
                return None
            time.sleep(2)
    open(path, "w", encoding="utf-8").write(html)
    return html


def _obj(s, start):
    try:
        return json.JSONDecoder().raw_decode(s, start)[0]
    except ValueError:
        return None


def zaznam(item_id, trh="normal.horde.eu"):
    """Jeden předmět: jméno, vendor, ceny a prodeje na trhu. None, když stránka neexistuje."""
    html = _html(item_id)
    if not html:
        return None
    s = html.replace('\\"', '"')
    g = lambda c: None if c is None else round(c / 10000, 4)
    out = {"id": int(item_id), "name": None, "vendor_sell": 0, "vendor_buy": None, "na_aukci": False}
    meta = re.search(r'"name":"((?:[^"\\]|\\.)*)","quality":"[a-z]+","icon"[^{}]*?"vendorSell":(\d+)[^{}]*?"vendorBuyPrice":(null|\d+)', s)
    if meta:
        out["name"] = json.loads('"%s"' % meta.group(1))
        out["vendor_sell"] = g(int(meta.group(2)))
        out["vendor_buy"] = None if meta.group(3) == "null" else g(int(meta.group(3)))
    i = s.find('{"market":"forever.%s"' % trh)
    p = _obj(s, i) if i >= 0 else None
    if p and p.get("pricesAvailable") is not False and p.get("minBuyout"):
        out.update(na_aukci=bool(p.get("listed")), min=g(p.get("minBuyout")), median=g(p.get("median")),
                   median7d=g(p.get("median7d")), median30d=g(p.get("median30d")), low30d=g(p.get("low30d")),
                   nabidka=p.get("quantity"), cas=p.get("capturedAt"))
        # prodeje za den stojí ve stejném objektu za historyPoints
        j = s.find('"soldPerDay":', i)
        k = s.find('{"market":"forever.', i + 10)
        if j > 0 and (k < 0 or j < k):
            m = re.match(r'"soldPerDay":([\d.]+)', s[j:])  # bývá i null
            out["prodej_den"] = float(m.group(1)) if m else None
    return out


def ceny(ids, trh="normal.horde.eu"):
    ids = sorted({int(x) for x in ids})
    with ThreadPoolExecutor(8) as ex:
        return {str(i): z for i, z in zip(ids, ex.map(lambda x: zaznam(x, trh), ids)) if z}


if __name__ == "__main__":
    a = sys.argv[1:]
    trh = "normal.horde.eu"
    if a[:1] == ["--trh"]:
        trh, a = a[1], a[2:]
    json.dump(ceny(a, trh), sys.stdout, ensure_ascii=False, indent=1)
