"""Follow the statistics tabs embedded by the school's athletics page."""

from lxml import html


def source(page):
    if page and b"stats-iframe" in page:
        import re

        match = re.search(rb'stats-iframe path="(/[\w-]+/stats/season/\d+)"', page)
        if match:
            return "https://wmt.games" + match[1].decode()
    if not page or b"wmt.games/" not in page:
        return None
    urls = html.fromstring(page).xpath(
        '//*[starts-with(@src,"https://wmt.games/")]/@src'
    )
    return next((u.split("?")[0] for u in urls if "/stats/season/" in u), None)


def decode(raw):
    import base64
    import gzip
    import json

    data = json.loads(raw)
    if "__gz" in data:
        data = json.loads(gzip.decompress(base64.b64decode(data["__gz"])))
    return data


def read(raw, year):
    data = decode(raw)
    team = data["team"]
    if team["academicYear"] != year or team["sportCode"] != "WSB":
        raise ValueError("wrong embedded season or sport")
    tabs = {t["title"]: t for t in data["tabs"]}
    overall = next(t for t in tabs["Individual"]["children"] if t["title"] == "Overall")
    rows = {}
    for tab in overall["children"]:
        table = tab["tables"][0]
        footer = table["footer"][0]
        if footer[0]["value"] != "Totals":
            raise ValueError("no team totals")
        rows[tab["title"]] = {
            h["key"]: str(c["value"])
            for h, c in zip(table["head"][1:], footer, strict=True)
        }
    b, p, f = (rows[k] for k in ("Batting", "Pitching", "Fielding"))
    values = dict(
        bat=dict(
            GP=b["cGames"],
            AVG=b["sBattingAverage"],
            SLG=b["sSluggingPct"],
            OBP=b["sOnBasePct"],
            AB=b["sAtBats"],
            TB=b["sTotalBases"],
            H=b["sHits"],
        ),
        pitch=dict(
            IP=p["sInningsPitched"],
            H=p["sHitsAllowed"],
            BB=p["sBasesOnBallsAllowed"],
            SO=p["sStrikeouts"],
        ),
        field=dict(
            PO=f["sPutouts"], A=f["sAssists"], E=f["sErrors"], FLD=f["sFieldingPct"]
        ),
    )
    log = next(t for t in tabs["Game by Game"]["children"] if t["title"] == "Hitting")
    games = log["tables"][0]["body"]
    results = tuple(sum(r[2]["value"].startswith(k) for r in games) for k in "WLT")
    if results != tuple(team[k] for k in ("wins", "losses", "ties")):
        raise ValueError("embedded record disagrees with game log")
    return values, results


def archive(host, year):
    sport = "sb" if host == "lsusports.net" else "softball"
    if host in ("ukathletics.com", "gamecocksonline.com"):
        return f"https://{host}/sports/softball/cumestats/season/{year}/"
    if host == "clemsontigers.com":
        return f"https://{host}/sports/softball/stats/season/{year-1}"
    slug = (
        f"{year-1}-{year%100:02}"
        if host
        in (
            "hawkeyesports.com",
            "clemsontigers.com",
            "virginiasports.com",
            "golobos.com",
            "fightingirish.com",
            "arkansasrazorbacks.com",
            "ramblinwreck.com",
        )
        else str(year)
    )
    return f"https://{host}/sports/{sport}/stats/season/{slug}"
