# Řidičák volně

Na zkoušku připraven. Bez omezení.

Svobodná aplikace pro přípravu na české teoretické zkoušky v autoškole. První vydání je určené pro skupinu B. Výuka bude zdarma, bez reklam a bez účtu. Projekt je nezávislý na Ministerstvu dopravy.

## Zkušební verze

Zkušební verze obsahuje ověřený výběr oficiálních otázek pro skupinu B. Rozsah a vydání věstníku najdeš v aplikaci pod „Nápověda a zdroje“. Nabízí procvičování s okamžitou zpětnou vazbou, časovaný trénink, opakování chyb, katalog a offline použití po prvním načtení. Úplná zkouška skupiny B zůstává podmíněná ověřením rozsahu databáze a médií.

### Cloudflare Pages

| Nastavení | Hodnota |
| --- | --- |
| Repozitář | `Jyskra/ridicak-volne` |
| Produkční větev pro tento test | `preview` |
| Framework | None |
| Kořen | Kořen repozitáře |
| Build command | `node scripts/build.mjs` |
| Build output directory | `dist` |

Po úspěšném prvním buildu přidej `ridicakvolne.jirkos.dev` v **Custom domains**. Aplikace načítá prověřené otázky z verzovaného souboru v repozitáři. Při buildu ani během studia se k Ministerstvu nepřipojuje.

### Spuštění na počítači

    node scripts/build.mjs
    python -m http.server 8765 --directory dist

Otevři `http://localhost:8765/`. Zkušební verze používá statické HTML, CSS a JavaScript moduly s testy v Node.js. Data o pokroku zůstávají v úložišti daného prohlížeče.

## Development

Python 3.11 or newer is required for the acquisition pipeline. Run the tests from the repository root.

    python -m pip install -r requirements-pipeline.txt
    python -m unittest discover -s pipeline/tests -v
    node --test tests/model.test.mjs
    node scripts/build.mjs

- [Architecture](docs/ARCHITECTURE.md)
- [Data acquisition](docs/DATA_PIPELINE.md)
- [Source research and verification](docs/DATA_VERIFICATION.md)
- [Examination rules](docs/EXAM_RULES.md)
- [Implementation roadmap](docs/ROADMAP.md)
- [Release checklist](docs/RELEASE_CHECKLIST.md)
- [Contributing](CONTRIBUTING.md)

Original code is [MIT-licensed](LICENSE). Official questions and multimedia have [separate rights](DATA_LICENSE.md).
