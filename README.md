# �idi��k voln�

Na zkou�ku p�ipraven. Bez omezen�.

Svobodn� aplikace pro p��pravu na �esk� teoretick� zkou�ky v auto�kole. Prvn� vyd�n� je ur�en� pro skupinu B. V�uka bude zdarma, bez reklam a bez ��tu. Projekt je nez�visl� na Ministerstvu dopravy.

**Stav v�voje.** P�ipravujeme a ov��ujeme zdrojov� data. Zat�m nen� schv�len� datab�ze skupiny B ani ve�ejn� aplikace. K p��prav� u� te� m��ete pou��t [ofici�ln� cvi�n� eTesty](https://etesty.md.gov.cz/ro/Home/).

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
