# Svědci Herčíka: pravidla pro práci v repu

Stránka party ve WoW Forever (`build.py` → `site/`), addon `addon/SvedciKronika` a `runlog.py` na záznam výprav.

- **Repo je na GitHubu veřejné.** Do souborů, `SMYCKY.md` ani commit zpráv nepiš nic o domácím serveru, síti,
  ostatních repech ani nic soukromého. README drž na pár řádků. Ranní běh na serveru je popsaný v RUNBOOK repa smart-home.
- Push na GitHub `main` stránku nasadí (GitHub Actions); jen na Kozlovo slovo. Na `apps` pushuj normálně.
- Workflow sám commituje `history/` na GitHubu: před commitem `git pull --ff-only`.
- Podrobný popis funkcí a klíčů v `party.json` a `titles.json` je v README do commitu 55cbbfa (`git show 55cbbfa:README.md`).
- Po výpravě (asi 2× týdně) v jedné session: `python3 runlog.py <SavedVariables>` → `runs/`, rozdíl `history/`
  před a po večeru, zápis do `kronika.json`, nové varianty do `titles.json` a tituly pro statistiky, které mají jen
  „Objevitel“. Obnovu titulů nabídni sám.
- Titul tvrdí jen to, co dokazuje jeho statistika (žádná příčina smrti, role, třída ani místo navíc); dungeon
  a zóna jen v kronice a v titulech bossů toho dungeonu.
- Hospodský humor jen v titulech, kronice a hláškách bossů; jinde na stránce čísla.
- Ceny z aukce (profese, upgrady, writy) ber z MCP Umbral Market, aukce party je `realm: pve`, `faction: horde`, EU.
  Kde ceny jdou ven (karta, text partě, stránka), stojí u nich odkaz „Data by Umbral Market“ (umbralmarket.com/forever).
- API klíče jen načíst ve vnořeném shellu (`set -a; . <soubor>`), soubor nikdy nečti ani nevypisuj.
