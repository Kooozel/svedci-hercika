# Svědci Herčíka: pravidla pro práci v repu

Stránka party ve WoW Forever (`build.py` → `site/`). V repu je jen to, co web potřebuje; nic jiného sem nepřidávej.

- **Repo je na GitHubu veřejné.** Do souborů ani commit zpráv nepiš nic o domácím serveru, síti,
  ostatních repech ani nic soukromého. README drž na pár řádků. Ranní běh na serveru je popsaný v RUNBOOK repa smart-home.
- Push na GitHub `main` stránku nasadí (GitHub Actions); jen na Kozlovo slovo. Na `apps` pushuj normálně.
- Workflow sám commituje `history/` na GitHubu: před commitem `git pull --ff-only`.
- Podrobný popis funkcí a klíčů v `party.json` a `titles.json` je v README do commitu 55cbbfa (`git show 55cbbfa:README.md`).
- Do `kronika.json`, `titles.json` a `hlasky.json` se zapisuje po výpravě; postup a podklady jsou v soukromém sesterském repu (registr rep).
- Titul tvrdí jen to, co dokazuje jeho statistika (žádná příčina smrti, role, třída ani místo navíc); dungeon
  a zóna jen v kronice a v titulech bossů toho dungeonu.
- Hospodský humor jen v titulech, kronice a hláškách bossů; jinde na stránce čísla.
