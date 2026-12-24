# Division I softball, 2021–2026

Run with Python 3.10+ and internet access from the repository directory.

```sh
python -m pip install -r requirements.txt
python scrape.py
python -m unittest -v
```

A partial run exits with status 1 after writing the CSVs. Back up existing results before refreshing. A zero-row run preserves an existing softball.csv.

## Reviewing the data

- `softball.csv` has one row per accepted team-season. Source links to the school's season page, including pages that embed WMT statistics. Target_Source links to the following season's statistics or overall schedule. Wins, Losses and Ties are for the feature season.
- `missing.csv` lists rejected and unavailable candidate seasons. A missing season can still supply a target via its official schedule if the overall record is available and covers at least 20 games.
- `schools.txt` is a manually compiled directory. Hyphens encode spaces. Optional first and last seasons default to 2021 and 2026. Historical membership and shutdowns may affect coverage.
- `records2026.csv` transcribes the [NCAA RPI table](https://www.ncaa.com/rankings/softball/d1/ncaa-womens-softball-rpi) through June 4, 2026, with school name mappings. This is a fixed snapshot. Division I and non-Division I wins and losses are added for the 2026 record check. Ties come from school records.

## Methods and limitations on the scraper

Use overall cumulative team totals including postseason games. The parser supports SIDEARM HTML, embedded season totals and WMT tables linked by schools. It compares games played to the game log, checks batting average and slugging against counts, and checks fielding percentage against the published rate. It compares the win-loss record to the school schedule when readable and to the 2026 NCAA snapshot where available. Discrepancies can arise from forfeits, missing game reports or incomplete archives. These checks cannot establish that every game was posted.

Rates are fractions rounded to six decimal places. OBP is published OBP. ISO is published slugging minus batting average, so rounding can affect the last digit. WHIP uses hits allowed plus pitching walks divided by innings, with .1 and .2 representing one and two outs. SO/BB uses pitching strikeouts divided by pitching walks. FLD% is (putouts + assists) / (putouts + assists + errors). Win% credits ties as half a win.

Train on rows with a nonblank Next_Season_Win% only. Use the six requested feature columns and exclude source URLs. Targets never skip a season. No 2027 targets are included.
