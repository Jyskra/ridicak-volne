# Řidičák volně

Na zkoušku připraven. Bez omezení.

Svobodná aplikace pro přípravu na české teoretické zkoušky v autoškole. První vydání je určené pro skupinu B. Výuka bude zdarma, bez reklam a bez účtu. Projekt je nezávislý na Ministerstvu dopravy.

**Stav vývoje.** Připravujeme a ověřujeme zdrojová data. Zatím není schválená databáze skupiny B ani veřejná aplikace. K přípravě už teď můžete použít [oficiální cvičné eTesty](https://etesty.md.gov.cz/ro/Home/).

## Development

Python 3.11 or newer is required for the acquisition pipeline. Run the tests from the repository root.

    python -m pip install -r requirements-pipeline.txt
    python -m unittest discover -s pipeline/tests -v

- [Architecture](docs/ARCHITECTURE.md)
- [Data acquisition](docs/DATA_PIPELINE.md)
- [Source research and verification](docs/DATA_VERIFICATION.md)
- [Examination rules](docs/EXAM_RULES.md)
- [Implementation roadmap](docs/ROADMAP.md)
- [Release checklist](docs/RELEASE_CHECKLIST.md)
- [Contributing](CONTRIBUTING.md)

Original code is [MIT-licensed](LICENSE). Official questions and multimedia have [separate rights](DATA_LICENSE.md).
