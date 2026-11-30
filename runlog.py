"""Záznamy výprav z addonu SvedciKronika do runs/*.json, podklad pro kroniku.

  python3 runlog.py cesta/k/SvedciKronika.lua
      přečte SavedVariables (WTF/Account/<ÚČET>/SavedVariables/SvedciKronika.lua) a každou výpravu
      uloží jako runs/RRRR-MM-DD-dungeon.json: smrti, souboje a wipy, bossové, loot a rolly, levely
      a čas strávený mrtvý. Příčinu smrti, kdo pullnul a rozbité CC addon ve Forever nevidí
      (combat log je pro addony zakázaný), ty dají jen data z /combatlog.

Addon zapisuje surová fakta, tady se z nich dělá souhrn. Jména z hry se párují se slugy z party.json
("Kozel Mourningale" i jen "Kozel" → kozel-mourningale)."""
import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs"
MIN_EVENTS = 3          # kratší záznam je jen průchod instancí, ne výprava
WIPE_GAP = 60           # smrti nejvýš minutu po sobě patří k jednomu wipu
WIPE_PULL = 300         # pull nejvýš 5 min před první smrtí je ten, co wipe začal
QUALITY = {"9d9d9d": "poor", "ffffff": "common", "1eff00": "uncommon", "0070dd": "rare",
           "a335ee": "epic", "ff8000": "legendary"}
QUALITY_IQ = {0: "poor", 1: "common", 2: "uncommon", 3: "rare", 4: "epic", 5: "legendary"}
KEEP_QUALITY = {"uncommon", "rare", "epic", "legendary"}


# ---------- Lua SavedVariables ----------

class LuaError(ValueError):
    pass


def parse_lua(text):
    """SavedVariables → {jméno proměnné: hodnota}. Umí jen to, co WoW zapisuje: tabulky, řetězce,
    čísla, true/false/nil a komentáře."""
    p = _Lua(text)
    out = {}
    while True:
        p.ws()
        if p.i >= len(p.s):
            return out
        name = p.ident()
        p.ws()
        p.expect("=")
        out[name] = p.value()


class _Lua:
    def __init__(self, s):
        self.s, self.i = s, 0

    def ws(self):
        while self.i < len(self.s):
            if self.s[self.i].isspace():
                self.i += 1
            elif self.s.startswith("--", self.i):
                end = self.s.find("\n", self.i)
                self.i = len(self.s) if end < 0 else end + 1
            else:
                return

    def expect(self, ch):
        if not self.s.startswith(ch, self.i):
            raise LuaError(f"čekal jsem {ch!r} na pozici {self.i}: {self.s[self.i:self.i + 30]!r}")
        self.i += len(ch)

    def ident(self):
        m = re.compile(r"[A-Za-z_][A-Za-z0-9_]*").match(self.s, self.i)
        if not m:
            raise LuaError(f"čekal jsem jméno na pozici {self.i}")
        self.i = m.end()
        return m.group()

    def value(self):
        self.ws()
        c = self.s[self.i]
        if c == "{":
            return self.table()
        if c == '"':
            return self.string()
        m = re.compile(r"-?(?:0x[0-9a-fA-F]+|\d+\.?\d*(?:[eE][-+]?\d+)?|inf|nan)").match(self.s, self.i)
        if m:
            self.i = m.end()
            t = m.group()
            if "x" in t:
                return int(t, 16)
            return float(t) if any(ch in t for ch in ".eEin") else int(t)
        word = self.ident()
        if word in ("true", "false"):
            return word == "true"
        if word == "nil":
            return None
        raise LuaError(f"neznámá hodnota {word!r}")

    def string(self):
        self.expect('"')
        out = []
        while True:
            c = self.s[self.i]
            if c == '"':
                self.i += 1
                return "".join(out)
            if c == "\\":
                n = self.s[self.i + 1]
                if n.isdigit():
                    m = re.compile(r"\d{1,3}").match(self.s, self.i + 1)
                    out.append(chr(int(m.group())))
                    self.i = m.end()
                    continue
                out.append({"n": "\n", "t": "\t", "r": "\r", "\n": "\n"}.get(n, n))
                self.i += 2
                continue
            out.append(c)
            self.i += 1

    def table(self):
        self.expect("{")
        arr, obj = [], {}
        while True:
            self.ws()
            if self.s[self.i] == "}":
                self.i += 1
                break
            if self.s[self.i] == "[":
                self.i += 1
                key = self.value()
                self.ws()
                self.expect("]")
                self.ws()
                self.expect("=")
                obj[key] = self.value()
            else:
                arr.append(self.value())
            self.ws()
            if self.s[self.i] in ",;":
                self.i += 1
        # WoW píše seznamy jako {"a", "b"} i jako {[1] = "a", [2] = "b"}
        if obj and all(isinstance(k, int) for k in obj) and not arr:
            keys = sorted(obj)
            if keys == list(range(1, len(keys) + 1)):
                return [obj[k] for k in keys]
        if not obj:
            return arr
        for n, v in enumerate(arr, 1):
            obj[n] = v
        return obj


def fix_bytes(s):
    """WoW zapisuje UTF-8 bajty; parser je čte po znacích jako latin-1, tady se vrátí zpět."""
    try:
        return s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


def load_saved(path):
    raw = Path(path).read_bytes().decode("latin-1")
    data = parse_lua(raw)
    return _deep(data.get("SvedciKronikaDB") or {}, fix_bytes)


def _deep(v, fn):
    if isinstance(v, str):
        return fn(v)
    if isinstance(v, list):
        return [_deep(x, fn) for x in v]
    if isinstance(v, dict):
        return {(_deep(k, fn) if isinstance(k, str) else k): _deep(x, fn) for k, x in v.items()}
    return v


# ---------- jména → slugy ----------

def _norm(s):
    return unicodedata.normalize("NFC", s).lower().strip()


def slug_map(party):
    """Mapa normalizované jméno z hry → slug. Celé jméno vždy, křestní jen když je jednoznačné."""
    slugs = [s for p in party.get("players", []) for s in p.get("chars", [])]
    full = {_norm(s.replace("-", " ")): s for s in slugs}
    first = {}
    for s in slugs:
        first.setdefault(_norm(s.split("-")[0]), []).append(s)
    out = dict(full)
    for k, v in first.items():
        if len(v) == 1:
            out.setdefault(k, v[0])
    return out


def resolver(party):
    m = slug_map(party)

    def who(name):
        if not name:
            return name
        base = name.split("-")[0] if "-" in name and " " not in name else name   # realm za pomlčkou
        # Forever: UnitName dává "Zrza-Jegod" (příjmení jako realm), chat "Zrza Jegod"
        return m.get(_norm(name.replace("-", " "))) or m.get(_norm(name)) or m.get(_norm(base)) or name
    return who


# ---------- souhrn výpravy ----------

def clock(sec):
    sec = int(sec or 0)
    return f"{sec // 60}:{sec % 60:02d}"


def parse_loot(msg, me):
    """Řádek loot chatu → {kind, who, item, id, quality, roll}. Anglický klient."""
    msg = re.sub(r"^\|HlootHistory:\d+\|h\[Loot\]\|h: ", "", msg)     # Forever: odkaz na historii lootu
    # barva je |cffRRGGBB (starší klienti) nebo |cnIQ2: (Forever, číslo kvality)
    m = re.search(r"\|c(?:[fF]{2}([0-9a-fA-F]{6})|nIQ(\d):)\|Hitem:(\d+)[^|]*\|h\[([^\]]+)\]\|h\|r", msg)
    if not m:
        return None
    color, iq, iid, item = m.group(1), m.group(2), int(m.group(3)), m.group(4)
    quality = QUALITY_IQ.get(int(iq), iq) if iq else QUALITY.get(color.lower(), color.lower())
    text = msg[:m.start()] + "ITEM" + msg[m.end():]
    out = {"item": item, "id": iid, "quality": quality}
    pats = [
        (r"^You receive loot: ITEM", "loot", None),
        (r"^You won: ITEM", "won", None),
        (r"^(.+?) receives? loot: ITEM", "loot", 1),
        (r"^(.+?) won: ITEM", "won", 1),
        (r"^You have selected (Need|Greed|Disenchant) for: ITEM", "choice_me", None),
        (r"^(.+?) (?:has|have) selected (Need|Greed|Disenchant) for: ITEM", "choice", 1),
        (r"^(?:Need|Greed|Disenchant) Roll - (\d+) for ITEM by (.+?)$", "roll", 2),
        (r"^(.+?) passed on: ITEM", "pass", 1),
    ]
    for pat, kind, g in pats:
        mm = re.match(pat, text.rstrip("."))
        if mm:
            out["kind"] = kind
            who = mm.group(g) if g else me
            out["who"] = me if who in ("You", "you") else who
            if kind == "choice_me":
                out["kind"], out["roll"] = "choice", mm.group(1).lower()
            if kind == "choice":
                out["roll"] = mm.group(2).lower()
            if kind == "roll":
                out["value"] = int(mm.group(1))
            return out
    return None


def summarize(run, party):
    who = resolver(party)
    events = run.get("events") or []
    me = who(run.get("me"))
    start = run.get("start", 0)
    day = datetime.fromtimestamp(start).strftime("%Y-%m-%d") if start else "?"

    deaths, pulls, ccs, bosses, res, levels, loot, alive = [], [], [], [], [], [], [], []
    corpse_runs = []
    fights = []                     # [{start, end, mob, by, deaths}]
    fight = None
    for ev in events:
        k, t = ev.get("e"), ev.get("t", 0)
        if k == "pull":
            fight = {"start": t, "mob": ev.get("mob"), "by": who(ev.get("by")), "deaths": []}
            fights.append(fight)
            pulls.append({"t": clock(t), "by": who(ev.get("by")), "mob": ev.get("mob"), "how": ev.get("how")})
        elif k == "calm":
            if fight:
                fight["end"] = t
            fight = None
        elif k == "death":
            d = {"t": clock(t), "who": who(ev.get("who"))}
            d["_t"] = t
            if ev.get("env"):
                d["by"] = f"prostředí: {ev['env'].lower()}"
            else:
                if ev.get("by"):
                    d["by"] = who(ev["by"])
                if ev.get("spell"):
                    d["spell"] = ev["spell"]
            if ev.get("amount"):
                d["hit"] = ev["amount"]
            if fight is not None and ev.get("fight"):
                fight["deaths"].append(d["who"])
                d["pull_by"] = fight["by"]
            deaths.append(d)
        elif k == "alive":
            alive.append((who(ev.get("who")), ev.get("dead", 0)))
            if ev.get("how") == "res":          # addon 0.2+: zvednut na místě (kdo, bez combat logu nevíme)
                res.append({"t": clock(t), "who": who(ev.get("who")), "by": None, "spell": None,
                            "in_combat": bool(ev.get("fight"))})
            elif ev.get("how") == "ghost":
                corpse_runs.append(who(ev.get("who")))
        elif k == "res":
            res.append({"t": clock(t), "who": who(ev.get("who")), "by": who(ev.get("by")),
                        "spell": ev.get("spell"), "in_combat": bool(ev.get("fight"))})
        elif k == "ccbreak":
            ccs.append({"t": clock(t), "by": who(ev.get("by")), "aura": ev.get("aura"),
                        "mob": ev.get("mob"), "with": ev.get("with")})
        elif k == "boss":
            bosses.append({"t": clock(t), "name": ev.get("name")})
        elif k == "level":
            levels.append({"t": clock(t), "who": who(ev.get("who")), "level": ev.get("level")})
        elif k == "loot":
            item = parse_loot(ev.get("msg", ""), run.get("me"))
            if item and item["quality"] in KEEP_QUALITY and item["kind"] in ("loot", "won", "choice", "roll"):
                item["who"] = who(item["who"])
                item["t"] = clock(t)
                loot.append(item)

    size = max(len(run.get("party") or {}), 1)
    need = max(3, size - 1) if size >= 3 else size
    wipes = find_wipes(deaths, fights, need)
    for d in deaths:
        d.pop("_t", None)

    def count(items, key):
        out = {}
        for i in items:
            if i.get(key):
                out[i[key]] = out.get(i[key], 0) + 1
        return dict(sorted(out.items(), key=lambda kv: -kv[1]))

    dead_time = {}
    for name, sec in alive:
        dead_time[name] = dead_time.get(name, 0) + int(sec or 0)
    stop = run.get("stop") or (start + (events[-1].get("t", 0) if events else 0))
    got = [i for i in loot if i["kind"] == "loot"]       # "won" i "receives loot" je tentýž kus
    needs = [i for i in loot if i["kind"] == "choice" and i.get("roll") == "need"]

    return {
        "date": day,
        "dungeon": run.get("zone"),
        "recorder": me,
        "manual": bool(run.get("manual")),
        "minutes": round((stop - start) / 60) if start else None,
        "party": sorted({who(n) for n in (run.get("party") or {})}),
        "deaths": deaths,
        "deaths_by_player": count(deaths, "who"),
        "killers": count(deaths, "by"),
        "wipes": wipes,
        "pulls": len(pulls),
        "pulls_by_player": count(pulls, "by"),
        "deadly_pulls": [p for p in (
            {"t": clock(f["start"]), "by": f["by"], "mob": f["mob"], "deaths": len(f["deaths"])}
            for f in fights) if p["deaths"]],
        "cc_breaks": ccs,
        "bosses": bosses,
        "res": res,
        "corpse_runs": count([{"who": w} for w in corpse_runs], "who"),
        "dead_seconds": dict(sorted(dead_time.items(), key=lambda kv: -kv[1])),
        "levels": levels,
        "loot": got,
        "needs": needs,
        "mobs": dict(sorted((run.get("mobs") or {}).items(), key=lambda kv: -kv[1])),
    }


def find_wipes(deaths, fights, need):
    """Wipe = aspoň `need` různých lidí mrtvých v řadě smrtí, kde mezi sousedními je nejvýš WIPE_GAP.
    Podle času, ne podle souboje zapisovatele: když umře on, jeho souboj skončí a smrti ostatních
    by do něj nepadly. Mob, puller a čas jsou z posledního pullu nejvýš WIPE_PULL před první smrtí."""
    groups, cur = [], []
    for d in sorted(deaths, key=lambda d: d["_t"]):
        if cur and d["_t"] - cur[-1]["_t"] > WIPE_GAP:
            groups.append(cur)
            cur = []
        cur.append(d)
    if cur:
        groups.append(cur)
    out = []
    for g in groups:
        if len({d["who"] for d in g}) < need:
            continue
        first = g[0]["_t"]
        pull = None
        for f in fights:
            if first - WIPE_PULL <= f["start"] <= first:
                pull = f
        out.append({"t": clock(pull["start"] if pull else first), "mob": pull and pull["mob"],
                    "pull_by": pull and pull["by"], "deaths": len(g)})
    return out


def run_name(summary):
    d = re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", summary["dungeon"] or "run")
               .encode("ascii", "ignore").decode().lower()).strip("-")
    return f"{summary['date']}-{d}"


def show(path):
    path = Path(path)
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


# ---------- main ----------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("saved", nargs="?", help="SvedciKronika.lua ze SavedVariables")
    a = ap.parse_args(argv)
    if not a.saved:
        ap.error("chybí cesta k SvedciKronika.lua")
    party = json.loads((ROOT / "party.json").read_text(encoding="utf-8"))
    db = load_saved(a.saved)
    RUNS.mkdir(exist_ok=True)
    seen = {}
    for run in db.get("runs") or []:
        if len(run.get("events") or []) < MIN_EVENTS:
            continue
        s = summarize(run, party)
        name = run_name(s)
        seen[name] = seen.get(name, 0) + 1
        if seen[name] > 1:
            name += f"-{seen[name]}"
        path = RUNS / f"{name}.json"
        path.write_text(json.dumps(s, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{show(path)}: {s['minutes']} min, {len(s['deaths'])} smrtí, "
              f"{len(s['wipes'])} wipů, {len(s['bosses'])} bossů")
    return 0


if __name__ == "__main__":
    sys.exit(main())
