# Ověření verze 2.0

Lokálně 12. 12. 2026 na sestavení `917d61fee3950af2`. Testovací pokusy vznikaly v oddělených profilech.

| Kontrola | Výsledek |
| --- | --- |
| JavaScript | 26 z 26 včetně kontroly revizí, chybných dat, importu, opakování a bodových hranic 42/43 |
| Python s Pillow | 76 ze 76 včetně odmítnutí kandidáta a změny podkladů platnosti |
| Chromium 158, Firefox 153, WebKit 26.5 | 23 z 23 v každém enginu |
| Deterministické losování | 10 000 nad archivem a dalších 10 000 nad aktivním výběrem, z toho 5 000 s možností videa a 5 000 bez videa |
| Vizuální kontrola | 25 stavů ve dvou velikostech a dvou tématech, 100 PNG. V testovaných stavech žádný horizontální přesah a žádné automaticky zachycené porušení kontrolovaných pravidel axe-core 4.14.1 |

## Opakování

Z kořene repozitáře spusť v izolovaném prostředí s Node.js a Pythonem následující příkazy.

```sh
python -m pip install -r requirements-pipeline.txt Pillow==13.0.0
python -m pip check
python -m unittest discover -s pipeline/tests -v
node --test tests/*.test.mjs
node scripts/build.mjs
python -m pip install playwright==1.62.0
python -m playwright install --with-deps chromium firefox webkit
for browser in chromium firefox webkit; do
  BROWSER="$browser" python tests/browser_smoke.py || exit 1
done
npm install --prefix .work/qa --ignore-scripts axe-core@4.14.1
AXE_PATH=.work/qa/node_modules/axe-core/axe.min.js python tests/visual_review.py
```

`CHROMIUM_PATH` umožňuje použít vlastní Chromium. Bez `AXE_PATH` proběhne jen pořízení snímků a kontrola šířky. Výstup je v `.work/screens`. CI kontroluje Python, build a scénáře v Chrome. Další dva enginy a vizuální kontrola byly spuštěny místně. Text „Preview generation failed: mismatch“ patří k negativnímu testu importu. Rozhodující je návratový kód celé sady.

## Rozsah

- Rozlišení 320 × 568, 390 × 844, 430 × 932, 768 × 1 024 a 1 440 × 900. Kontrola při dvojnásobné základní velikosti textu, focus, klávesové zkratky, mapa, výsledky, chybové stavy a validace zápisu.
- Obnova časovače, dvě karty, migrace původního formátu, první instalace bez výzvy k aktualizaci, nový worker čekající při testu a následná obnova odpovědí i původního limitu.
- Režim bez sítě v Chromiu a Firefoxu. WebKit při simulaci offline přeruší reload dřív, než jej dostane worker. V jeho scénáři proto místní server na všechny požadavky vrací 503. Otestované jsou také obrázky na vyžádání, hromadné stažení a přechod do offline testu.
- Zobrazení videootázky, adresa klipu a odpovědi se testují bez stahování celého MP4. Vysvětlení v testovacích scénářích jsou výhradně zkušební data.
- Automatické kontroly WCAG 2 A/AA, 2.1 A/AA a 2.2 AA nenahrazují vyzkoušení VoiceOver, TalkBack a instalace na skutečném zařízení. Pokrytí větví nebylo měřeno. Výsledky [živého auditu](CATALOGUE_AUDIT.md) jsou vedeny odděleně.

## Závislosti

Klient nemá běhové závislosti z npm. Kontrola verzí balíčků pipeline proti PyPI vedla k aktualizaci Soup Sieve na [4.1.4](https://pypi.org/project/soupsieve/4.1.4/) kvůli hlášením u předchozí verze včetně [GHSA-mmhr-3c5m-f64f](https://github.com/advisories/GHSA-mmhr-3c5m-f64f). Po aktualizaci prošlo všech 76 testů s Pillow, kontrola závislostí i opakované porovnání uložených podkladů s totožným výsledkem. Na preview byly ověřeny hlavičky CSP, Referrer-Policy, Permissions-Policy a X-Content-Type-Options.
