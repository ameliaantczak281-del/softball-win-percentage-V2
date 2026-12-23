import unittest
from scrape import parse, link, schools

PAGE = "<h1>2023 Softball Cumulative Statistics</h1>"
for columns, numbers in [
    ("AVG SLG OBP GP", ".300 .480 .400 51"),
    ("IP H BB SO W-L", "100.2 80 20 90 30-20-1"),
    ("PO A E", "300 90 10"),
]:
    PAGE += (
        "<table><tr><th>Player</th><th>"
        + "</th><th>".join(columns.split())
        + "</th></tr><tr><th>Totals</th><td>"
        + "</td><td>".join(numbers.split())
        + "</td></tr></table>"
    )


class TestScrape(unittest.TestCase):
    def test_overall(self):
        self.assertEqual(
            parse(PAGE, 2023),
            [0.4, 0.18, round(300 / 302, 6), 4.5, 0.975, round(30.5 / 51, 6)],
        )

    def test_reject(self):
        for page in (
            PAGE.replace("2023", "2024"),
            PAGE.replace("100.2", "100.3"),
            PAGE.replace("Totals", "Opponents"),
        ):
            with self.assertRaises(ValueError):
                parse(page, 2023)

    def test_target(self):
        rows = {
            y: [pct, "", "url"] for y, pct in [(2021, 0.5), (2022, 0.6), (2024, 0.7)]
        }
        self.assertEqual(
            [
                r[-2]
                for r in link(rows, {2021: (5, 5, 0), 2022: (6, 4, 0), 2024: (7, 3, 0)})
            ],
            [0.6, "", ""],
        )

    def test_directory(self):
        names, hosts, years = zip(*schools())
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(hosts), len(set(hosts)))
        self.assertTrue(all(years))


class TestExport(unittest.TestCase):
    def test_records_and_targets(self):
        import csv
        from scrape import ROOT, FIELDS, NCAA

        with (ROOT / "softball.csv").open() as stream:
            reader = csv.DictReader(stream)
            self.assertEqual(reader.fieldnames, FIELDS)
            rows = list(reader)
        self.assertTrue(rows)
        keyed = {(r["Team"], int(r["Season"])): r for r in rows}
        self.assertEqual(len(keyed), len(rows))
        for (team, year), row in keyed.items():
            w, l, t = (int(row[k]) for k in ("Wins", "Losses", "Ties"))
            self.assertAlmostEqual(
                float(row["Win%"]), (w + t / 2) / (w + l + t), delta=0.00000051
            )
            if year == 2026 and team in NCAA:
                self.assertEqual((w, l), NCAA[team][:2])
            target = row["Next_Season_Win%"]
            self.assertEqual(bool(target), bool(row["Target_Source"]))
            if (team, year + 1) in keyed:
                self.assertEqual(target, keyed[team, year + 1]["Win%"])
            elif target:
                self.assertTrue(row["Target_Source"].endswith(f"/schedule/{year+1}"))
            if year == 2026:
                self.assertFalse(target)
        with (ROOT / "missing.csv").open() as stream:
            missing = {(r["Team"], int(r["Season"])) for r in csv.DictReader(stream)}
        self.assertFalse(missing.intersection(keyed))
        self.assertEqual(
            set(keyed) | missing, {(n, y) for n, h, ys in schools() for y in ys}
        )
