"""Import Fantasy Football Calculator PPR ADP or a local FantasyPros export."""
from collections import Counter
import csv
from datetime import date
from http.client import HTTPException
import json
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

URL = "https://fantasyfootballcalculator.com/api/v1/adp/ppr?position=all&teams=12&year={}"


def download(year):
    url = URL.format(year)
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "ff-dashboard/0.1"})
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        if exc.code != 403:
            raise
        raise ValueError(
            f"Fantasy Football Calculator refused the HTTP request (403). "
            f"Save {url} as {year}.json and use --json-dir with the download directory."
        ) from exc
    except HTTPException as exc:
        raise ValueError(f"Incomplete API response: {exc}") from exc


def calculator_records(year, payload):
    if not isinstance(payload, dict) or str(payload.get("status")).lower() != "success":
        raise ValueError("Fantasy Football Calculator returned an unsuccessful response")
    meta = payload.get("meta")
    players = payload.get("players")
    if not isinstance(meta, dict) or not isinstance(players, list) or not players:
        raise ValueError("Missing draft metadata or players")
    if str(meta.get("type")).upper() not in ("PPR", "FULL PPR", "FULL-PPR") or str(meta.get("teams")) != "12":
        raise ValueError("Expected 12-team full-PPR draft data")
    start = date.fromisoformat(str(meta.get("start_date")))
    end = date.fromisoformat(str(meta.get("end_date")))
    if start.year != year or end.year != year or start > end:
        raise ValueError(f"Unexpected draft dates for {year}: {start} to {end}")

    records = []
    seen = set()
    for player in players:
        if not isinstance(player, dict):
            raise ValueError("Invalid player entry")
        identifier = str(player.get("player_id") or "").strip()
        name = str(player.get("name") or "").strip()
        position = str(player.get("position") or "").strip().upper()
        adp = float(str(player.get("adp")))
        if (not identifier or identifier in seen or not name or not position
                or not math.isfinite(adp) or adp <= 0):
            raise ValueError(f"Invalid or duplicate player entry at row {len(records) + 1}")
        seen.add(identifier)
        records.append(dict(season=year, adp_rank=None, player_name=name,
                            team=player.get("team"), position=position,
                            positional_adp_rank=None, adp=adp, ffc_player_id=identifier,
                            times_drafted=player.get("times_drafted"), stdev=player.get("stdev"),
                            high=player.get("high"), low=player.get("low"),
                            teams=12, total_drafts=meta.get("total_drafts"),
                            start_date=start, end_date=end))

    # Stable sort preserves the source order for equal rounded ADPs.
    records.sort(key=lambda row: row["adp"])
    positions = Counter()
    for rank, row in enumerate(records, 1):
        positions[row["position"]] += 1
        row["adp_rank"] = rank
        row["positional_adp_rank"] = positions[row["position"]]
    return records


def fantasypros_records(table, year):
    if not table:
        raise ValueError("Empty ADP file")
    headers = [h.strip().lower().rstrip(".") for h in table[0]]

    def column(*names):
        return next((headers.index(name) for name in names if name in headers), None)

    rank = column("rank", "#")
    player = column("player", "player name", "player (bye)", "player team (bye)",
                     "player (team)", "player team", "player (team) bye")
    position = column("pos", "position")
    average = column("avg", "adp", "average", "avg adp", "consensus")
    team = column("team")
    espn = column("espn")
    if None in (rank, player, position, average):
        raise ValueError(f"Unexpected ADP headers: {headers}")
    required_width = 1 + max(i for i in (rank, player, position, average, team, espn) if i is not None)
    records = []
    seen = set()
    for row in table[1:]:
        if not any(row) or (len(row) == 1 and not row[0].isdigit()):
            continue
        if len(row) < required_width:
            raise ValueError("Incomplete ADP row")
        number = int(row[rank])
        pos = re.fullmatch(r"([A-Z/]+)\s*(\d*)", row[position].strip())
        adp = float(row[average])
        name = re.sub(r"\s*\(\s*\d+\s*\)$", "", row[player].strip())
        club = row[team].strip() if team is not None else ""
        if not club:
            suffix = re.search(r"\s+\(?([A-Z]{2,4})\)?$", name)
            if suffix and suffix[1] not in {"II", "III", "IV", "VI"}:
                club = suffix[1]
                name = name[:suffix.start()]
        if not name or not pos or number < 1 or number in seen or not math.isfinite(adp) or adp <= 0:
            raise ValueError(f"Invalid or duplicate ADP row at rank {number}")
        seen.add(number)
        source = row[espn].strip() if espn is not None else ""
        records.append(dict(season=year, adp_rank=number, player_name=name, team=club,
                            position=pos[1], positional_adp_rank=pos[2], adp=adp,
                            espn_adp="" if source in ("-", "—", "N/A") else source))
    if not records or seen != set(range(1, len(records) + 1)):
        raise ValueError("Missing consensus ranks")
    return sorted(records, key=lambda item: item["adp_rank"])


def save_season(year, data_dir, csv_dir=None, json_dir=None):
    if csv_dir is None:
        if json_dir is None:
            payload = download(year)
        else:
            with (json_dir / f"{year}.json").open(encoding="utf-8-sig") as file:
                payload = json.load(file)
        records = calculator_records(year, payload)
        source = "fantasyfootballcalculator"
    else:
        with (csv_dir / f"{year}.csv").open(encoding="utf-8-sig", newline="") as file:
            records = fantasypros_records(list(csv.reader(file)), year)
        if len(records) < 150:
            raise ValueError(f"Only {len(records)} players in FantasyPros export. Expected at least 150.")
        source = "fantasypros"
    path = data_dir / source / f"adp_ppr_{year}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        pending = Path(tmp) / path.name
        with pending.open("w", encoding="utf-8", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
        pending.replace(path)
    return path, len(records)
