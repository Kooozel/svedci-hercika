"""Převezme JSON z vestavěného prohlížeče a uloží ho do souboru, aniž by prošel kontextem.

python3 prijem.py <soubor.json>   (na pozadí; čeká až 5 minut na port 8765)
Pak v prohlížeči na stránce Wowheadu: location.href = 'http://127.0.0.1:8765/#' + encodeURIComponent(data)
Lokální stránka pošle obsah za # sama sobě a server ho uloží; v prohlížeči se ukáže „uloženo“.
"""
import http.server, json, sys, time

OUT = sys.argv[1]
PAGE = b"""<!DOCTYPE html><meta charset="utf-8"><p id=s>ukladam</p><script>
fetch('/', {method: 'POST', body: decodeURIComponent(location.hash.slice(1))})
  .then(r => r.text()).then(t => document.getElementById('s').textContent = t);
</script>"""
hotovo = False


def zapis(data):
    """Jeden recept na řádek, ať je změna po patchi v gitu čitelná."""
    d = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    with open(OUT, "w", encoding="utf-8") as f:
        if isinstance(data, dict) and isinstance(data.get("recipes"), list):
            hlava = {k: v for k, v in data.items() if k != "recipes"}
            f.write(d(hlava)[:-1] + ',"recipes":[\n' + ",\n".join(d(r) for r in data["recipes"]) + "\n]}\n")
        else:
            f.write(d(data))


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(PAGE)

    def do_POST(self):
        global hotovo
        body = self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8")
        try:
            data = json.loads(body)
            zapis(data)
            msg, hotovo = f"uloženo: {OUT} ({len(body)} znaků)", True
        except ValueError as e:
            msg = f"chyba: {e}"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(msg.encode("utf-8"))
        print(msg, flush=True)


s = http.server.HTTPServer(("127.0.0.1", 8765), H)
s.timeout = 10
konec = time.time() + 300
while not hotovo and time.time() < konec:
    s.handle_request()
