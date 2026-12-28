# Hagerstown fantasy football analytics

A Python pipeline for the analyses in `notebooks/Hagerstown.ipynb`. It saves season snapshots and generates static JSON that a website can fetch. The original notebook remains a historical, exploratory reference; its unfinished playoff-performance comparison is not published as a result.

## Setup

Use Python 3.10 or newer. Runtime dependency versions are pinned in `requirements.txt`.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -c requirements.txt -e .
```

Set `ESPN_LEAGUE_ID`, `ESPN_S2`, and `ESPN_SWID` in the environment, or place them in the existing `~/Projects/.secrets/espn.env` file. Existing environment variables take precedence. Do not put credentials in this repository. Collection is the only step that accesses ESPN; invoke it only when authorized:

```sh
ff-dashboard fetch --start-year 2021 --end-year 2025 --data-dir data
```

This writes one local snapshot per season, overwriting files for those years. Snapshots include league member names and scores and should be treated as private. The `data/` and `output/` directories are ignored by Git. Choose only seasons available to the league; collection failures should be corrected and the command rerun.

Generate website data from the saved snapshots without network access:

```sh
ff-dashboard generate --start-year 2021 --end-year 2025 --data-dir data --output-dir output
```

Both endpoints of the year range are inclusive. Each requested snapshot must exist and identify the matching year. Generation overwrites its four JSON files and the three website files. For a fully offline example, use `--start-year 2025 --end-year 2025 --data-dir tests/fixtures`; sample output is in `examples/` and contains fictional data.

## View the website locally

`generate` also writes a small static website (`index.html`, `app.js`, `style.css`) next to the JSON. Serve it on this computer only and open the printed address:

```sh
ff-dashboard generate --start-year 2021 --end-year 2026
ff-dashboard serve
```

The server binds to `127.0.0.1` (default port 8000; change with `--port`) and serves `output/` unless `--dir` is given. The page has three tabs: waiver adds (season and position filters, top 25 with a show-all toggle), regular-season standings, and playoffs and championships. The standings and playoff tabs can show all managers or only those in the most recent season, with stats from every year. The data includes league members' names, so don't publish it without the league's agreement. `ff-dashboard serve --dir examples` shows the fictional example. The site source is in `src/ff_dashboard/web/`.

## View rankings in the terminal

These commands calculate and display rankings directly from saved snapshots, without network access or writing output files:

```sh
ff-dashboard standings
ff-dashboard standings 2022 2024
ff-dashboard playoffs
ff-dashboard waivers all
ff-dashboard waivers 2025
ff-dashboard waivers 2021 2025 --limit 25
```

Each command accepts `all` (the default for standings and playoffs), one year, or an inclusive start and end year. `all` uses every four-digit season JSON file in `data/`, even if years are missing; an explicit range requires a snapshot for every year. Each table starts with the seasons it used. Add `--data-dir tests/fixtures` to use the fictional example, or specify another snapshot directory. Decimals are shown to two places, percentages as fractions, and `-` means a value is unavailable. Waiver tables show the top 10 rows by default; `--limit 0` shows all. Waiver rows represent player-seasons rather than combined player totals.

## Website data contract

All files are UTF-8 JSON. `metadata.json` has `schema_version` (currently 1), an ordered `seasons` array, and `source_current_weeks` keyed by season. No generation timestamp is included, so identical snapshots produce identical output.

- `standings.json`: array of manager names, wins, losses, `win_pct`, and `current`, sorted by rounded win percentage descending, then wins descending, then name. A manager with no wins or losses has a null percentage.
- `playoff_appearances.json`: array of manager names, playoff appearances, `seasons`, `playoff_pct`, `championships`, and `current`, sorted by rounded percentage descending, then seasons descending, then name. `seasons` counts only seasons whose playoff field is decided; a manager with none has a null percentage that sorts last.
- `waivers.json`: `all_seasons` and `by_season` rankings with player ID, name, position, total starter points (rounded to two decimals), weeks started, year, and `vor`; `replacement_standards` maps each season and position to its standard. Rankings sort by VOR descending, then points descending, year, and name. A missing standard or VOR is null and sorts last.

As in the notebook, managers are identified by full name; ties are excluded from win percentage. A completed season uses final standing for playoff appearances; after the regular season an ongoing season uses current standing. A season still in its regular season counts toward neither appearances nor seasons, unlike the notebook, which counted it as a season without an appearance. Waiver rankings exclude every drafted player, count only non-bench/non-IR lineup appearances, and use the season average of each week's bottom three nonzero starter scores at each position as replacement level. Positions outside QB, RB, WR, and TE have no replacement standard. `championships` counts completed seasons with a final standing of 1. `current` is true for managers with a team in the most recent analyzed season. These are notebook definitions, not claims about actual transactions or playoff qualification history.

The draft functions in `ff_dashboard.draft` preserve the notebook's regular-season and playoff score selection, including its fixed week 17 limit and two-week score adjustment. The notebook's comparison function has no implementation; it remains intentionally unfinished. Its score-selection assumptions should be reviewed before completing it.

## Tests

```sh
python -m unittest discover -s tests -v
```

Tests use fictional snapshots and do not contact ESPN. To refresh the sample outputs after changing analytics, run the offline generation command above with `--output-dir examples`.

## Weekly tight end scoring

Run `python -m ff_dashboard.nflverse` after installation to refresh 2021–2026
from the public [nflverse weekly player releases](https://github.com/nflverse/nflverse-data/releases/tag/stats_player).
Each successful import writes `data/nflverse/te_YEAR.csv` with all source columns
for TE rows in regular season weeks 1–17, regardless of fantasy roster status.
The command reports available weeks and exits nonzero if any season fails.
Check coverage before comparing season totals. Missing rows do not imply zero points.
`player_id` is the NFL GSIS identifier. `fantasy_points_ppr` uses nflverse scoring
and has not been reconciled with ESPN league settings.

## Yearly full-PPR ADP

```sh
ff-dashboard fetch-adp --start-year 2021 --end-year 2026
```

The default source is [Fantasy Football Calculator](https://fantasyfootballcalculator.com/adp/ppr/12-team/all).
Its [public JSON API](https://help.fantasyfootballcalculator.com/article/42-adp-rest-api)
requires no login or browser. It updates daily. Use the same start and end
year for a single season. Each request uses 12-team PPR mock drafts for
consistency across seasons. Hagerstown used 8 or 10 teams, so compare
positional ranks with care when translating overall picks to rounds.

Each successful year replaces `data/fantasyfootballcalculator/adp_ppr_YEAR.csv`.
The importer checks the scoring format, team count and sample dates. It reports
the player count and continues after failed years, returning nonzero if any
failed. Review the date range and coverage before using a season as a preseason
benchmark. The API sample may include drafts after kickoff.

Each player row includes the source-specific `ffc_player_id`, ADP, draft sample
dates and available draft counts and dispersion statistics. Overall and positional
ranks start at 1 in ascending ADP order, retaining API order for ties.
These IDs are independent of ESPN IDs.

If the server returns HTTP 403, the same yearly JSON exports can be saved
from a browser ([2021](https://fantasyfootballcalculator.com/api/v1/adp/ppr?position=all&teams=12&year=2021), [2022](https://fantasyfootballcalculator.com/api/v1/adp/ppr?position=all&teams=12&year=2022), [2023](https://fantasyfootballcalculator.com/api/v1/adp/ppr?position=all&teams=12&year=2023), [2024](https://fantasyfootballcalculator.com/api/v1/adp/ppr?position=all&teams=12&year=2024), [2025](https://fantasyfootballcalculator.com/api/v1/adp/ppr?position=all&teams=12&year=2025), [2026](https://fantasyfootballcalculator.com/api/v1/adp/ppr?position=all&teams=12&year=2026)).
Save the raw JSON files as `2021.json` through `2026.json` in a separate
directory such as `data/ffc-import/`. Keep them separate from the ESPN season
snapshots in `data/`. To run the same validation and conversion offline, use

```sh
ff-dashboard fetch-adp --start-year 2021 --end-year 2026 --json-dir data/ffc-import
```

To import FantasyPros consensus PPR exports offline, append
`--csv-dir /path/to/exports`. Name each file `YEAR.csv` and include Rank, Player,
POS (e.g. TE3), AVG, and optionally Team and ESPN columns. The importer assumes
full PPR and uses the filename for the season. It requires at least 150 consecutive
ranks and writes separate files under `data/fantasypros/adp_ppr_YEAR.csv`.

## Tight end draft scatter plot

Run `ff-dashboard plot-te-adp` after importing Fantasy Football Calculator
ADP and nflverse TE stats. Open `output/plots/te_adp/index.html` directly.
The standalone HTML supports season toggles, search, point details and SVG
export. The same directory contains `player_seasons.csv` and `unmatched.csv`.
Use `--data-dir` and `--output-dir` to change the input and output directories.

The default range is 2021–2025. After refreshing the 2026 data, run
`ff-dashboard plot-te-adp --start-year 2021 --end-year 2026`. Each season
must have TE records in every week from 1 through 17. Check the source for
final Week 17 results before including a season, since a partial week can
already have rows. The chart uses raw 12-team ADP and sums recorded PPR
points, including zeroes. It matches unique normalized names within each
season, ignoring punctuation and suffixes. Missing or ambiguous matches
are reported separately. Review the draft sample dates before interpreting
the results as preseason expectations.
