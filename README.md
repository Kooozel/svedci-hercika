# Svědci Herčíka

Přehled naší party ve WoW Forever: příští dungeon, ready check questů, postavy s výbavou, profese,
novinky od včerejška, tituly a kronika výprav. Data z Blizzard API (záloha: Armory). Stránku staví
GitHub Actions na GitHub Pages při pushi na `main` a každé ráno.

```bash
python3 build.py                          # stránka do site/index.html
python3 -m unittest discover -s tests     # testy bez sítě a klíčů
```

`skill/profese` je skill pro Claude Code: nejlevnější cesta levelování profese s cenami z aukce
(Umbral Market), recepty z Wowheadu a skillem z API, výstupem je karta PNG.
