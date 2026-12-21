---
name: profese
description: Profese ve WoW Forever pro postavu party, s cenami z aukce a kartou PNG ke sdílení. Použij, když se má levelovat profese („BS z 236 na 300“, „kolik stojí tailoring na 300“) nebo hledá, co vyrábět na zisk („co se vyplatí šít na prodej“, „čím vydělat profesí“).
---

# Profese: levelování a zisk

Skripty leží ve složce tohoto skillu. Výsledkem je **karta** (PNG s cestou, kterou Kozel pošle partě) a krátká odpověď v chatu. Čísla
počítají skripty v této složce, ne ruka, aby každý běh počítal stejně. Ceny rychle stárnou, proto
výsledek patří do scratchpadu, nikdy do repa.

## Kroky

1. **Zadání.** Postava (slug z `party.json`), profese, cíl skillu (výchozí 300). Skill a známé recepty
   přijdou z Blizzard API, které se mění až po odhlášení postavy. Číslo z API uveď a nech Kozla ho
   opravit, když postava právě hraje. Režim je **cesta** (levelování) nebo **zisk** (co vyrábět
   na prodej při současném skillu); kroky 2 a 3 jsou pro oba stejné.
2. **Specializace.** Čti `prof_spec` v `party.json` (např. Johnie: Armorsmith). U profese se
   specializacemi (Blacksmithing, Leatherworking, Engineering), kde zápis chybí, se jednou zeptej
   a odpověď tam zapiš.
3. **Recepty.** Cache je v `recepty/<Profese>.json` (všechny recepty profese, se specializací).
   Stáhni ji znovu, jen když chybí, `cesta.py` hlásí, že je starší než 30 dní, nebo vyšel patch
   Forever. Wowhead blokuje stahování mimo prohlížeč, proto se data přenesou z vestavěného prohlížeče
   přes `prijem.py`, a ne přes kontext:
   1. Na pozadí spusť `python3 prijem.py <složka skillu>/recepty/<Profese>.json`.
   2. Otevři `https://www.wowhead.com/forever/skill=<id>` (Alchemy 171, Blacksmithing 164,
      Enchanting 333, Engineering 202, Leatherworking 165, Tailoring 197, Cooking 185, First Aid 129).
   3. Přes `javascript_tool` spusť `window.__r = ` + obsah `wowhead.js`, pak
      `location.href = 'http://127.0.0.1:8765/#' + encodeURIComponent(window.__r)`.
   4. Stránka ukáže „uloženo“. Cache commitni (`git pull --ff-only` předtím), rozdíl po patchi
      je po receptech na řádcích.
4. **Výpočet.** Klíče API načti jen ve vnořeném shellu, soubor nečti:
   ```bash
   (set -a; . ~/.config/bnet/credentials.env; set +a; PROFESE_CACHE=<scratchpad>/cache \
    python3 cesta.py --postava <slug> --profese <Profese> [--od N] --out cesta-a.json)
   ```
   Když má postava sběrnou profesi na hlavní suroviny (Mining, Herbalism, Skinning), spusť druhou
   variantu s `--vlastni <id,id>` (id najdeš v `nakup` v `cesta-a.json`) do `cesta-b.json`.
   Vlastní suroviny se v cestě oceňují tím, co by vynesly na aukci. Karta pak rozloží hotovost
   na hodnotu vlastních surovin a to, co profese přidá navíc. `--max-ks` (výchozí 15 g) vyřadí recepty
   s drahým materiálem na kus. `--cas` (výchozí 0,3 g) je cena času za jeden craft: cesta pak
   nekrmí žluté a zelené recepty kvůli pár goldům. Pod tabulkou karta srovná až 4 cesty
   pro různou cenu času (od nejrychlejší po nejlevnější, s kusy, goldy a zlatem najednou), aby si
   Kozel vybral; jinou cestu do tabulky dá `--cas` s hodnotou, při které vyjde.
   Pro **zisk** místo toho `python3 zisk.py --postava <slug> --profese <Profese> [--skill N] --out zisk.json`.
   Řadí podle zisku za den; vendor recepty jsou v tabulce s hvězdičkou, protože zóna ani reputace
   nejsou v datech. Cooldowny zná jen ze seznamu `COOLDOWN_DNI` v `zisk.py`; nový zapiš tam.
5. **Kontrola.** Projdi `vynechane` v JSON. Recept za quest nebo od vendora, který by cestu výrazně
   zlevnil, zmiň v odpovědi jako možnost s háčkem (level questu, zóna, reputace). Skript ho
   nepočítá, protože cenu ani dostupnost nezná. Cesta je hotová, když má každý bod od `od` do `do`
   recept a Kozel ví, které plány koupit.
6. **Karta.** `uv run --with pillow python3 karta.py cesta-a.json <scratchpad>/karta-a.png`
   (zisk.json stejně, karta pozná režim sama)
   (a totéž pro variantu B). Kartu pošli přes `SendUserFile` a podívej se na ni (`Read`), jestli
   je celá. Variantu B posílej, jen když se od A liší o víc než ~20 g nebo jinými recepty.
7. **Odpověď v chatu.** Nejdřív verdikt jednou větou (čistě, varianta, datum cen). Pak text ke
   zkopírování partě (3–4 řádky: cesta po receptech, čistě, co nakoupit) a nakonec, co skript
   neví: vynechané quest a vendor recepty, odhadované prodeje za den a zda je plán na aukci
   opravdu k mání.

## Ceny z aukce (Umbral Market)

- Skripty berou ceny přes `aukce.py` z REST API Umbral Market: celý scan aukce a 90denní denní
  historii dvěma dotazy na dům, s mezipamětí na hodinu. Trh je `--trh normal.horde.eu`
  (ruleset normal|pvp|rp|rppvp, frakce alliance|horde|neutral). Ceny u vendora Umbral nemá:
  `aukce.py` je jednou stáhne z wow.gg do `recepty/vendor.json`; přibydou-li, commitni ho.
- MCP „Umbral Market“ (`search_items`, `get_item_prices`, `get_price_history`,
  `get_market_overview`) slouží k rychlým otázkám v chatu, ne do výpočtu: cena jednoho předmětu,
  zda plán nebo vzácný materiál je teď na aukci, vývoj ceny před nákupem a kontrola, jestli
  `get_market_overview` (rubrika crafts that pay) nenabízí ziskový recept, který `zisk.py` vynechal.
  Party ptej `realm: pve` a `faction: horde`, jinou aukci jen na Kozlovo slovo.
- Licence: kde ceny jdou ven (karta, text partě), stojí „Data by Umbral Market“
  (umbralmarket.com/forever). Karta to má v patičce; do textu partě přidej řádek s odkazem.

## Jak skripty počítají

- **Prodej** = 95 % nejnižší z aktuální ceny, mediánu 7 dní a mediánu 30 dní, nejméně cena
  u vendora. Na aukci se počítá nejvýš 2× denní prodej, zbytek jde vendorovi; cesta s tím počítá
  už při výběru receptu.
- **Nákup** = aktuální medián nabídky, cena u vendora, nebo vlastní výroba (bolt z látky, nit),
  podle toho, co je nejlevnější.
- **Zisk za den** = zisk za kus × odbyt; odbyt je nejvýš 20 kusů denně a nejvýš čtvrtina denních
  prodejů trhu, u receptů s cooldownem podle cooldownu.
- **Prodeje za den** jsou z TSM přes Umbral: průměr na jednu aukci regionu, ne součet. Blackwater
  (neutral) si bere 15 % místo 5 %; `AH_PODIL` počítá s frakční aukcí.
- **Prahy z Wowheadu opravuje hra** (`opravy.py`). Známý recept má práh učení nejvýš aktuální
  skill. Barvy, které Kozel nebo parta vidí ve hře (screen knihy receptů), zapiš do
  `recepty/pozorovani.json` (recept, skill, barva); prahy se posunou co nejméně, aby seděly.
  Wowhead se mýlí hlavně u receptů z questů (barvy začínají nulou).
- **Kusy na bod**: oranžový recept dá bod vždy, žlutý a zelený s pravděpodobností
  (šedá − skill) / (šedá − žlutá). Kusy na kartě jsou průměr. Každý kus navíc stojí `--cas`.
- **Recept je ve hře**, když ho postava zná, učí ho trenér, nebo je jeho plán na aukci. Recepty
  cizí specializace vyřadí `cesta.py` podle `prof_spec`.
- **Na čem to stojí** hlásí přeplněný trh a kroky, které by při ceně na 30denním minimu zdražily
  aspoň o 10 g.
