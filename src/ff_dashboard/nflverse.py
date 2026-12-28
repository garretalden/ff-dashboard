"""Import weekly tight end stats independently of ESPN roster history."""
import csv
import io
import sys
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

BASE = "https://github.com/nflverse/nflverse-data/releases/download/stats_player"


def tight_ends(source, year):
    reader = csv.DictReader(source)
    required = {"season", "season_type", "week", "position", "player_id", "fantasy_points_ppr"}
    missing = required.difference(reader.fieldnames or [])
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    rows = []
    for row in reader:
        if row["position"] != "TE" or row["season_type"] != "REG":
            continue
        if int(row["season"]) != year:
            raise ValueError("Unexpected season")
        if not 1 <= int(row["week"]) <= 17:
            continue
        if not row["player_id"] or not Decimal(row["fantasy_points_ppr"]).is_finite():
            raise ValueError("Invalid player or score")
        rows.append(row)
    if not rows:
        raise ValueError("No tight end records")
    return sorted(rows, key=lambda row: (int(row["week"]), row["player_id"]))


def refresh(year, directory):
    url = f"{BASE}/stats_player_week_{year}.csv"
    with urlopen(url, timeout=45) as response:
        rows = tight_ends(io.TextIOWrapper(response, encoding="utf-8-sig"), year)
    directory.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=directory,
                            delete=False) as temp:
        writer = csv.DictWriter(temp, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    Path(temp.name).replace(directory / f"te_{year}.csv")
    weeks = sorted({int(row["week"]) for row in rows})
    players = len({row["player_id"] for row in rows})
    print(f"{year}: {players} TEs, {len(rows)} rows, weeks {weeks}")


def main():
    failed = False
    for year in range(2021, 2027):
        try:
            refresh(year, Path("data/nflverse"))
        except (OSError, ValueError, csv.Error, ArithmeticError) as error:
            print(f"{year}: {error}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
