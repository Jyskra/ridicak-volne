"""Reconcile the effective e-Sbírka edition with a reviewed, offline catalogue."""

import argparse
import gzip
import json
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from bs4 import BeautifulSoup
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
APPROVED = ROOT / "web/data/signs.json"
SOURCE = "https://opendata.eselpoint.cz/datove-sady-esbirka/"
FILES = {
    "laws": "001PravniAktZneni",
    "map": "003PravniAktZneniFragment",
    "frag": "004PravniAktFragment",
    "bin": "010PravniAktBinarniSoubor",
}
HOST = "https://e-sbirka.gov.cz"
GROUPS = {"A": 1, "P": 2, "B": 3, "C": 4, "IZ": 5, "IP": 5, "IS": 5, "IJ": 5, "E": 6, "V": 8}


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def download(url, path):
    with urlopen(url, timeout=180) as response, path.with_suffix(".part").open("wb") as file:
        while block := response.read(1024 * 512):
            file.write(block)
    path.with_suffix(".part").replace(path)


def records(path, marker):
    # The bulk files expand to tens of GB. Only decode matching top-level objects.
    with gzip.open(path, "rb") as stream:
        tail = b""
        while block := stream.read(4_000_000):
            *rows, tail = (tail + block).split(b"\n},\n{\n")
            for row in rows:
                if marker in row:
                    yield row.split(b'"polo\xc5\xbeky":[\n{\n', 1)[-1]
        if marker in tail:
            yield tail.rsplit(b"\n}", 2)[0]


def edition(folder, date):
    rows = records(folder / "laws.gz", b'"akt-citace" : "294/2015 Sb."')
    laws = [json.loads(b"{" + row + b"}") for row in rows]
    (current,) = [
        x
        for x in laws
        if x["znění-datum-účinnosti-od"] <= date
        and (x["znění-datum-účinnosti-do"] or "9999") >= date
        and not x["znění-je-zrušen"]
        and not x["znění-nikdy-nebyl-účinný"]
        and "0000-00-00" not in x["iri"]
    ]
    return current


def extract(folder, law):
    marker = f'"znění-dokument-id" : {law["znění-dokument-id"]},'.encode()
    index = [json.loads(b"{" + r + b"}") for r in records(folder / "map.gz", marker)]
    ids = {str(i["právní-akt-fragment"]["fragment-id"]).encode() for i in index}
    texts = {}
    for raw in records(folder / "frag.gz", b'"fragment-id"'):
        key = raw.split(b'"fragment-id" : ', 1)[1].split(b",", 1)[0]
        if key in ids:
            texts[key.decode()] = json.loads(b"{" + raw + b"}")
            if len(texts) == len(ids):
                break
    if len(texts) != len(ids) or not ids:
        raise ValueError("Incomplete e-Sbírka export")
    save(folder / "index.json", index)
    save(folder / "texts.json", texts)


def rows(folder, law):
    texts = json.loads((folder / "texts.json").read_text())
    index = json.loads((folder / "index.json").read_text())
    result = []
    for item in index:
        if item["znění-dokument-id"] != law["znění-dokument-id"]:
            raise ValueError("Wrong edition")
        match = re.search(r"/priloha_(\d+)/(?:bod_(\d+)/)?frag_", item["iri"])
        if not match or int(match[1]) not in GROUPS.values():
            continue
        key = str(item["právní-akt-fragment"]["fragment-id"])
        markup = texts[key]["fragment-text"] or ""
        url = HOST + law["znění-eli"].replace("/eli/cz", "") + "#pril_" + match[1]
        if match[2]:
            url += "-bod_" + match[2]
        for row in BeautifulSoup(markup, "html.parser").select("tr"):
            if not row.td:
                continue
            cells = row.find_all(["td", "th"])
            images = [im["data-souborovy-dokument-id"] for im in row.select("img")]
            if not images:
                raise ValueError(f"No image in {key}: {row.get_text()}")
            if len(cells) == 1 and result[-1]["ids"] == ["E13"]:
                result[-1]["images"].extend(images)
                continue
            codes = re.findall(r"([A-Z]+)\s*(\d+[a-z]?)", cells[0].get_text(" "))
            if not codes or any(GROUPS.get(group) != int(match[1]) for group, _ in codes):
                raise ValueError(f"Unknown code in {key}: {cells[0]}")
            ids = [g + n for g, n in codes]
            if len(cells) == 3:
                for br in cells[2].find_all("br"):
                    br.replace_with("\n")
                lines = [" ".join(line.split()) for line in cells[2].get_text().splitlines() if line.strip()]
                name, meaning = lines[0], " ".join(lines[1:])
            elif ids in [["IS12b"], ["IS12c"]] and result[-1]["ids"] in [["IS12a"], ["IS12b"]]:
                name, meaning = result[-1]["name"], result[-1]["legal"]
            else:
                raise ValueError("Unexpected merged cell")
            if not meaning:
                raise ValueError(ids)
            result.append(
                {"ids": ids, "name": name, "legal": meaning, "source": url, "fragment": key, "images": images}
            )
    return result


def pieces(image, count):
    if count == 1:
        return [image]
    # The annex stacks the direction variants in code order on a white page.
    bands = []
    for y in range(image.height):
        line = image.crop((0, y, image.width, y + 1))
        if min(x[0] for x in line.getextrema()) < 160:
            if bands and y - bands[-1][1] <= 6:
                bands[-1][1] = y + 1
            else:
                bands.append([y, y + 1])
    if len(bands) != count:
        raise ValueError(f"Check split manually: {bands}, expected {count}")
    return [image.crop((0, top, image.width, bottom)) for top, bottom in bands]


def build(folder, target, law, refresh=False):
    raw = rows(folder, law)
    with gzip.open(folder / "bin.gz") as stream:
        binary = json.load(stream)["položky"]
    originals = {
        str(i["binární-soubor-id"]): o
        for i in binary
        for o in i["binární-soubor-obsah"]
        if o["cis-esb-typ-soubor-druh-obsahu-položka"] == "ORIGINAL"
    }
    (target / "signs").mkdir(parents=True, exist_ok=True)
    (folder / "original").mkdir(exist_ok=True)
    output = []
    for row in raw:
        ids = row.pop("ids")
        images = row.pop("images")
        cards = [
            dict(id=id, code=re.sub(r"(\d+)", r" \1", id), category=re.match("[A-Z]+", id)[0], **row, art=[])
            for id in ids
        ]
        for n, key in enumerate(images):
            meta = originals[key]
            url = meta["obsah-url"]
            if not url.startswith(HOST + "/sbr-externi/souborove-dokumenty/" + key + "/"):
                raise ValueError(url)
            file = folder / "original" / key
            if refresh or not file.exists() or file.stat().st_size != meta["obsah-velikost"]:
                download(url, file)
            if file.stat().st_size != meta["obsah-velikost"]:
                raise ValueError(f"Incomplete source image {key}")
            image = Image.open(file).convert("RGBA")
            page = Image.new("RGB", image.size, "white")
            page.paste(image, mask=image.getchannel("A"))
            cuts = pieces(page, len(cards)) if n == 0 else [page] * len(cards)
            for card, cut in zip(cards, cuts, strict=True):
                bounds = ImageChops.difference(cut, Image.new("RGB", cut.size, "white")).getbbox()
                if not bounds:
                    raise ValueError(key)
                path = Path("signs") / (card["id"] + (".webp" if not n else f"-{n}.webp"))
                cut.crop(bounds).save(target / path, lossless=True, method=4)
                card["art"].append(
                    {
                        "path": str(path),
                        "url": url,
                        "sha256": sha256((target / path).read_bytes()).hexdigest(),
                        "original": sha256(file.read_bytes()).hexdigest(),
                    }
                )
        output.extend(cards)
    return output


REFERENCE = ROOT / "pipeline/sign_reference.json"
RIGHTS = "e-Sbírka · vyhláška 294/2015 Sb. · úřední dílo podle § 3 písm. a) zákona 121/2000 Sb."
FIELDS = ("id", "code", "category", "name", "legal", "source", "fragment", "art")


def raw(cards):
    return [{field: card[field] for field in FIELDS} for card in cards]


def reference(cards):
    result = {}
    for card in raw(cards):
        key = card["id"]
        if key in result:
            raise ValueError(f"Duplicate code: {key}")
        # Ignore purely technical moves between legal editions when comparing meaning.
        values = [
            card["code"],
            card["category"],
            card["name"],
            card["legal"],
            [a["original"] for a in card["art"]],
        ]
        result[key] = sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()
    return dict(sorted(result.items()))


def diff(previous, current):
    return {
        "added": sorted(current.keys() - previous.keys()),
        "removed": sorted(previous.keys() - current.keys()),
        "changed": sorted(k for k in current.keys() & previous.keys() if previous[k] != current[k]),
    }


def city_bands(path, ids):
    # Only literal matches. Do not equate absence in one inventory with national rarity.
    with ZipFile(path) as archive, archive.open("dz_svisle.geojson") as file:
        counts = Counter(
            m[1].decode() for line in file if (m := re.search(rb'"OZNACENI"\s*:\s*"([A-Z]+\d+[a-z]?)"', line))
        )
    if not counts:
        raise ValueError("Check the inventory format")
    return {key: 1 + sum(counts[key] >= limit for limit in [10, 50, 150, 400]) for key in ids if counts[key]}


def validate(data, expected, folder):
    from datetime import date

    from .sign_course import course

    cards = data["cards"]
    actual = reference(cards)
    if actual != expected or not cards:
        raise ValueError(diff(expected, actual))
    if data["rights"] != RIGHTS or not re.fullmatch(r"SB-2015-00294_\d{4}-\d\d-\d\d", data["edition"]):
        raise ValueError("Missing or unknown source")
    start = data["edition"].split("_")[1]
    if date.fromisoformat(data["checked"]) < date.fromisoformat(start):
        raise ValueError("Edition not effective on verification date")
    files = set()
    primaries = set()
    for c in cards:
        code = c["id"]
        group = c["category"]
        prefix = HOST + "/sb/2015/294/" + start + "#pril_" + str(GROUPS[group])
        if not (
            re.fullmatch(group + r"\d+[a-z]?", code)
            and c["code"] == group + " " + code[len(group) :]
            and re.fullmatch(re.escape(prefix) + r"(?:-bod_\d+)?", c["source"])
            and c["fragment"].isdigit()
            and all(c[k].strip() for k in ("name", "legal", "cue", "tip"))
            and c["art"]
        ):
            raise ValueError("Invalid record: " + code)
        related = c["similar"]
        if len(set(related)) != len(related) or code in related or not set(related) <= actual.keys():
            raise ValueError("Invalid comparison: " + code)
        if c["art"][0]["sha256"] in primaries:
            raise ValueError("Duplicate primary image: " + code)
        primaries.add(c["art"][0]["sha256"])
        for n, art in enumerate(c["art"]):
            name = "signs/" + code + ("-" + str(n) if n else "") + ".webp"
            path = folder / name
            if (
                art["path"] != name
                or not re.fullmatch(
                    re.escape(HOST)
                    + r"/sbr-externi/souborove-dokumenty/(\d+)/ORIGINAL/STAHNI/esel_esb_binarni_obsah_\1_ORIGINAL\.tiff?",
                    art["url"],
                )
                or not re.fullmatch(r"[a-f0-9]{64}", art["original"])
                or sha256(path.read_bytes()).hexdigest() != art["sha256"]
            ):
                raise ValueError("Invalid image or attribution: " + name)
            with Image.open(path) as image:
                if image.format != "WEBP":
                    raise ValueError(name)
                image.load()
            files.add(path)
    if files != set((folder / "signs").glob("*")):
        raise ValueError("Orphaned images")
    if cards != course(raw(cards)):
        raise ValueError("Regenerate the teaching data")
    return {
        "verified": len(cards),
        "images": len(files),
        "categories": dict(Counter(c["category"] for c in cards)),
    }


def main():
    from datetime import date
    from tempfile import mkdtemp

    from .sign_course import course

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="download and stage an e-Sbírka review using this cache")
    parser.add_argument("--reuse", action="store_true", help="use already downloaded source archives")
    parser.add_argument("--date", type=date.fromisoformat, default=date.today())
    parser.add_argument("--city", type=Path, help="check the optional Plzeň inventory ZIP")
    args = parser.parse_args()
    approved = json.loads(APPROVED.read_text())
    expected = json.loads(REFERENCE.read_text())
    if not args.source:
        print(validate(approved, expected, APPROVED.parent))
        if args.city:
            bands = city_bands(args.city, expected)
            print("Local codes:", len(bands))
            if bands != json.loads((REFERENCE.parent / "sign_city.json").read_text()):
                raise ValueError("City inventory differs. Stage a review with --source.")
        return
    cache = args.source
    cache.mkdir(parents=True, exist_ok=True)
    for name, file in FILES.items():
        path = cache / (name + ".gz")
        if not args.reuse or not path.exists():
            download(SOURCE + file + ".json.gz", path)
    day = args.date.isoformat()
    law = edition(cache, day)
    extract(cache, law)
    work = ROOT / ".work"
    work.mkdir(exist_ok=True)
    target = Path(mkdtemp(prefix="sign-review-", dir=work))
    print("Review only:", target, flush=True)
    cards = build(cache, target, law, refresh=not args.reuse)
    candidate = reference(cards)
    save(target / REFERENCE.name, candidate)
    report = dict(
        previous=approved["edition"], edition=law["znění-kód"], checked=day, **diff(expected, candidate)
    )
    save(target / "changes.json", report)
    save(target / "source.json", cards)
    print(report, flush=True)
    if args.city:
        save(target / "sign_city.json", city_bands(args.city, candidate))
    # Write the report before requiring reviewed tips for any new codes.
    data = {"edition": report["edition"], "checked": day, "rights": RIGHTS, "cards": course(cards)}
    print(validate(data, candidate, target))
    save(target / APPROVED.name, data)


if __name__ == "__main__":
    main()
