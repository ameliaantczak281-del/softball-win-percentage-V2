"""Collect overall softball team totals from public school archives."""

import csv
import re
import time
import wmt
from pathlib import Path
from urllib.request import Request, urlopen

from lxml import html

ROOT = Path(__file__).resolve().parent
FIELDS = "Team Season OBP ISO WHIP SO/BB FLD% Win% Next_Season_Win% Source Target_Source Wins Losses Ties".split()


def text(node):
    return " ".join(node.text_content().split())


def totals(doc):
    result = {}
    for table in doc.xpath("//table"):
        if "conference" in " ".join(map(text, table.xpath("./caption"))).lower():
            continue
        headers = []
        for row in table.xpath("./tr|./thead/tr|./tbody/tr|./tfoot/tr"):
            cells = [text(c) for c in row.xpath("./th|./td")]
            keys = [re.sub("[^A-Z]", "", c.upper()) for c in cells]
            if {"AVG", "IP", "FLD", "FLDPCT", "SLG", "PO"} & set(keys):
                headers = ["OBP" if key == "OB" else key for key in keys]
                continue
            if not headers or not any(
                k in ("TOTAL", "TOTALS", "TEAMTOTALS") for k in keys[:2]
            ):
                continue
            # SIDEARM sometimes combines the number and player cells.
            values = dict(zip(reversed(headers), reversed(cells)))
            for kind, required in [
                ("bat", {"AVG", "SLG", "OBP"}),
                ("pitch", {"IP", "BB", "H"}),
                ("field", {"PO", "A", "E"}),
            ]:
                if required <= values.keys():
                    result.setdefault(kind, values)
                    if len(result) == 3:
                        return result
    return result


def calculate(bat, pitch, field):
    innings, _, fraction = pitch["IP"].partition(".")
    if fraction not in ("", "0", "1", "2"):
        raise ValueError("invalid innings")
    outs = 3 * int(innings) + int(fraction or 0)
    walks = int(pitch["BB"])
    strikeouts = int(pitch.get("SO") or pitch["K"])
    good = int(field["PO"]) + int(field["A"])
    record = pitch.get("WL") or pitch.get("WLT")
    if record:
        wins, losses, *ties = map(int, re.split(r"\s*[-–]\s*", record))
        ties = ties[0] if ties else 0
    else:
        wins, losses, ties = int(pitch["W"]), int(pitch["L"]), int(pitch.get("T", 0))
    games = wins + losses + ties
    if bat.get("GP", "").isdigit():
        extra = int(bat["GP"]) - games
        if extra:
            raise ValueError("game count mismatch")
    stats = [
        float(bat["OBP"]),
        float(bat["SLG"]) - float(bat["AVG"]),
        3 * (walks + int(pitch["H"])) / outs,
        strikeouts / walks,
        good / (good + int(field["E"])),
        (wins + ties / 2) / games,
    ]
    if any(not 0 <= stats[i] <= 1 for i in (0, 4, 5)) or min(stats) < 0:
        raise ValueError("invalid totals")
    return [round(x, 6) for x in stats]


def embedded(doc):
    """Read the team footers, preceding the conference-only split."""
    import json

    scripts = doc.xpath('//script[@id="__NUXT_DATA__"]/text()')
    if not scripts:
        return {}
    items = json.loads(scripts[0])
    data = {}
    for item in items:
        if not isinstance(item, dict) or "whip" not in item or "playerName" not in item:
            continue
        if items[item["playerName"]] != "Totals":
            continue
        row = {k: items[v] for k, v in item.items() if v >= 0}
        if "atBats" in row:
            data.setdefault(
                "bat",
                dict(
                    AVG=row["battingAverage"],
                    SLG=row["sluggingPercentage"],
                    GP=row["gamesPlayed"],
                    OBP=row["onBasePercentage"],
                    AB=row["atBats"],
                    TB=row["totalBases"],
                    H=row["hits"],
                ),
            )
        elif "inningsPitched" in row:
            data.setdefault(
                "pitch",
                dict(
                    W=row["wins"],
                    L=row["losses"],
                    IP=row["inningsPitched"],
                    SO=row["strikeouts"],
                    H=row["hitsAllowed"],
                    BB=row["walksAllowed"],
                ),
            )
        elif "assists" in row:
            data.setdefault(
                "field",
                dict(
                    PO=row["putouts"],
                    A=row["assists"],
                    E=row["errors"],
                    FLD=row["fieldingPercentage"],
                ),
            )
        if len(data) == 3:
            break
    return data


def schedule(page, year):
    if not page:
        return None
    doc = html.fromstring(page)
    if not any(
        f"{year} softball schedule" in text(node).lower()
        for node in doc.xpath("//title|//h1|//h2")
    ):
        return None
    for node in doc.xpath(
        '//*[normalize-space(text())="Overall" or normalize-space(text())="OVERALL"]'
    ):
        value = " ".join(node.getparent().itertext()).split()
        match = re.search(
            r"Overall\s+(?:Wins?\s*)?(\d+)\s*(?:-|Losses)\s*(\d+)(?:\s*(?:-|Ties)\s*(\d+))?",
            " ".join(value),
            re.I,
        )
        if match:
            return tuple(map(int, match.groups("0")))


def extract(doc, year):
    if not any(
        str(year) in text(node)
        and ("softball" in text(node).lower() or "Cumulative Stats" in text(node))
        for node in doc.xpath("//title|//h1|//h2")
    ):
        raise ValueError("unconfirmed season")
    data = embedded(doc) or totals(doc)
    if len(data) != 3:
        raise ValueError("missing overall tables")
    bat = data["bat"]
    if "GPGS" in bat:
        bat["GP"] = bat["GPGS"].split("-")[0]
    return data


def parse(page, year):
    return calculate(**extract(html.fromstring(page), year))


def schools():
    for line in (ROOT / "schools.txt").read_text().splitlines():
        if line and not line.startswith("#"):
            name, host, *years = line.split()
            first, last = (years + ["2026"])[:2] if years else ("2021", "2026")
            yield name.replace("-", " "), host, range(int(first), int(last) + 1)


def game_record(doc, year, corroborated):
    for table in doc.xpath("//table"):
        rows = table.xpath(".//tr")
        if not rows or "w/l" not in text(rows[0]).lower():
            continue
        games = [r.xpath("./th|./td") for r in rows[1:]]
        games = [r for r in games if len(r) > 4 and text(r[3]) in ("W", "L", "T")]
        if games:
            dates = [text(r[0]) for r in games]
            if sum(date.endswith(str(year)[2:]) for date in dates) < len(dates) * (
                0.9 if corroborated else 1
            ):
                raise ValueError("game year mismatch")
            if not corroborated and not any(
                re.match(r"0?[56]/", date) for date in dates
            ):
                raise ValueError("no May/June results")
            return tuple(sum(text(r[3]) == outcome for r in games) for outcome in "WLT")
    raise ValueError("no game log")


def ncaa_records():
    with (ROOT / "records2026.csv").open() as stream:
        for row in csv.DictReader(stream):
            records = [list(map(int, row[k].split("-"))) for k in ("D1", "NonD1")]
            yield row["Team"], tuple(map(sum, zip(*records))) + (0,)


NCAA = dict(ncaa_records())


def validate(name, year, page, record, raw=None):
    if raw:
        data, results = wmt.read(raw, year)
    else:
        doc = html.fromstring(page)
        data = extract(doc, year)
        results = game_record(doc, year, record or (year == 2026 and name in NCAA))
    bat, pitch, field = (data[k] for k in ("bat", "pitch", "field"))
    if sum(results) != int(bat["GP"]):
        raise ValueError(f"game log {results} vs GP {bat['GP']}")
    if record and record != results:
        raise ValueError(f"schedule {record} vs log {results}")
    if year == 2026 and name in NCAA and results[:2] != NCAA[name][:2]:
        raise ValueError(f"NCAA {NCAA[name]} vs log {results}")
    for key, numerator in [("AVG", "H"), ("SLG", "TB")]:
        if abs(float(bat[key]) - int(bat[numerator]) / int(bat["AB"])) > 0.00051:
            raise ValueError("inconsistent " + key)
    pitch["WL"] = "-".join(map(str, results))
    stats = calculate(**data)
    if abs(stats[4] - float(field["FLD"])) > 0.00051:
        raise ValueError("inconsistent fielding")
    return stats, results


def fetch(url, folder, key):
    import gzip
    import os

    cache = os.environ.get("SOFTBALL_CACHE")
    if cache:
        path = Path(cache) / folder / key
        if not path.exists():
            return None
        return gzip.open(path).read()
    try:
        with urlopen(
            Request(url, headers={"User-Agent": "SoftballStats/1.0"}), timeout=22
        ) as response:
            return response.read()
    finally:
        time.sleep(1)


def collect(school):
    name, host, years = school
    rows, errors, records = {}, [], {}
    base = f"https://{host}/sports/softball"
    for year in years:
        key = f"{host}-{year}"
        try:
            try:
                record = schedule(fetch(f"{base}/schedule/{year}", "sched", key), year)
            except (OSError, ValueError, html.etree.LxmlError):
                record = None
            if (
                record
                and sum(record) >= 20
                and (year != 2026 or NCAA.get(name, ())[:2] == record[:2])
            ):
                records[year] = record
            url = f"{base}/stats/{year}"
            try:
                page = fetch(url, "pages", key)
            except OSError as exc:
                if getattr(exc, "code", None) != 404:
                    raise
                page = None
            if not page:
                url = wmt.archive(host, year)
                page = fetch(url, "wpages", key)
            if not page:
                raise ValueError("archive unavailable")
            embed = wmt.source(page)
            raw = None
            if embed:
                season_id = int(embed.rstrip("/").split("/")[-1])
                raw = fetch(
                    f"https://wmt.games/proxy-api/teams/{season_id}/season",
                    "fullstats",
                    key,
                )
                if not raw:
                    raise ValueError("embedded tables unavailable")
            stats, results = validate(name, year, page, record, raw)
            records[year] = results
            rows[year] = [name, year, *stats, "", url]
        except (
            StopIteration,
            AttributeError,
            OSError,
            KeyError,
            ValueError,
            TypeError,
            IndexError,
            ZeroDivisionError,
            html.etree.LxmlError,
        ) as exc:
            errors.append([name, year, str(exc)])
    link(rows, records)
    for year, row in rows.items():
        target = ""
        if year + 1 in records:
            target = (
                rows[year + 1][9] if year + 1 in rows else f"{base}/schedule/{year+1}"
            )
        row.extend([target, *records[year]])
    return list(rows.values()), errors


def link(rows, records):
    for year, row in rows.items():
        if year + 1 in records:
            wins, losses, ties = records[year + 1]
            row[-2] = round((wins + ties / 2) / (wins + losses + ties), 6)
    return list(rows.values())


def main():
    rows, errors = [], []
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(5) as pool:
        for results, missing in pool.map(collect, schools()):
            rows.extend(results)
            errors.extend(missing)
    for filename, header, data in [
        ("softball.csv", FIELDS, rows),
        ("missing.csv", ["Team", "Season", "Reason"], errors),
    ]:
        path = ROOT / filename
        if not data and filename == "softball.csv" and path.exists():
            continue
        with path.open("w", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(sorted(data))
    print(f"{len(rows)} rows, {len(errors)} missing")
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
