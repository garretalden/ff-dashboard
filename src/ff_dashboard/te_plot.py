"""Build an offline tight end draft scatter plot from local CSVs."""
from collections import defaultdict
import csv
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import unicodedata


def identity(name):
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub("[^a-z]", "", re.sub(r"\s+(jr|sr|ii|iii|iv)\.?$", "", name.strip()))


def read_rows(path, year):
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            if int(row["season"]) != year:
                raise ValueError(f"Wrong season in {path}")
            yield row


def number(value):
    try:
        n = Decimal(value)
    except (InvalidOperation, TypeError):
        raise ValueError(f"Invalid numeric value {value!r}") from None
    if not n.is_finite():
        raise ValueError("Nonfinite value in plot inputs")
    return n


def season_rows(root, year):
    totals = defaultdict(Decimal)
    names = defaultdict(set)
    games = set()
    for row in read_rows(root / "nflverse" / f"te_{year}.csv", year):
        week = int(row["week"])
        if row["season_type"] != "REG" or row["position"] != "TE" or not 1 <= week <= 17:
            continue
        pid = row["player_id"]
        if not pid or (pid, week) in games:
            raise ValueError(f"{year} invalid or duplicate player-week {pid} / {week}")
        games.add((pid, week))
        names[identity(row["player_display_name"])].add(pid)
        totals[pid] += number(row["fantasy_points_ppr"])
    missing = sorted(set(range(1, 18)) - {week for _, week in games})
    if missing:
        raise ValueError(f"{year} incomplete nflverse coverage. Missing weeks {missing}")

    grouped = defaultdict(list)
    ids = set()
    for row in read_rows(root / "fantasyfootballcalculator" / f"adp_ppr_{year}.csv", year):
        if row["position"] != "TE":
            continue
        fid = row["ffc_player_id"]
        if not fid or fid in ids or number(row["adp"]) <= 0:
            raise ValueError(f"{year} invalid or duplicate ADP entry {fid}")
        ids.add(fid)
        grouped[identity(row["player_name"])].append(row)
    if not grouped:
        raise ValueError(f"No TE ADP for {year}")

    matched, excluded = [], []
    used = set()
    for key, rows in grouped.items():
        for row in rows:
            result = dict(season=year, player_name=row["player_name"], ffc_player_id=row["ffc_player_id"],
                          adp=row["adp"], positional_adp_rank=row["positional_adp_rank"])
            if not key or len(rows) != 1 or len(names[key]) != 1:
                reason = "Ambiguous name" if names[key] else "No matching nflverse TE scores"
                excluded.append(dict(result, reason=reason))
                continue
            pid, = names[key]
            if pid in used:
                raise ValueError(f"Duplicate matched player {year} {pid}")
            used.add(pid)
            matched.append(dict(result, nflverse_id=pid, ppr_points=str(totals[pid])))
    return matched, excluded


def generate(years, root, output):
    points, exclusions = [], []
    for year in years:
        matched, skipped = season_rows(root, year)
        points.extend(matched)
        exclusions.extend(skipped)
    if not points:
        raise ValueError("No matched player-seasons")
    template = Path(__file__).with_name("web").joinpath("te_plot.html").read_text(encoding="utf-8")
    data = json.dumps(dict(years=years, points=points, excluded=len(exclusions))).replace("<", r"\u003c")
    output.mkdir(parents=True, exist_ok=True)
    base = ["season", "player_name", "ffc_player_id", "adp", "positional_adp_rank"]
    for filename, rows, fields in [("player_seasons", points, ["nflverse_id", "ppr_points"]),
                                   ("unmatched", exclusions, ["reason"])]:
        with (output / f"{filename}.csv").open("w", newline="", encoding="utf-8") as target:
            writer = csv.DictWriter(target, fieldnames=base + fields)
            writer.writeheader()
            writer.writerows(rows)
    (output / "index.html").write_text(template.replace("__DATA__", data), encoding="utf-8")
    print(f"{len(points)} player-seasons, {len(exclusions)} excluded. Saved {output / 'index.html'}")
