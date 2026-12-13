# Svědci Herčíka: pravidla pro práci v repu

Stránka party ve WoW Forever (`build.py` → `site/`), addon `addon/SvedciKronika` a `runlog.py` na záznam výprav.

- **Repo je na GitHubu veřejné.** Do souborů, `SMYCKY.md` ani commit zpráv nepiš nic o domácím serveru, síti,
  ostatních repech ani nic soukromého. README drž na pár řádků. Ranní běh na serveru je popsaný v RUNBOOK repa smart-home.
- Push na GitHub `main` stránku nasadí (GitHub Actions); jen na Kozlovo slovo. Na `apps` pushuj normálně.
- Workflow sám commituje `history/` na GitHubu: před commitem `git pull --ff-only`.
- Podrobný popis funkcí a klíčů v `party.json` a `titles.json` je v README do commitu 55cbbfa (`git show 55cbbfa:README.md`).
- Kronika (`kronika.json`) se píše s Kozlem po výpravě ze záznamu v `runs/`.
