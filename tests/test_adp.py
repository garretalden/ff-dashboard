import csv
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from ff_dashboard.adp import save_season
from ff_dashboard.cli import main


def response(year=2025, **metadata):
    meta = dict(type="PPR", teams=12, total_drafts=800,
                start_date=f"{year}-08-25", end_date=f"{year}-09-01")
    meta.update(metadata)
    players = [
        dict(player_id=21, name="Second TE", position="TE", team="BAL", adp=14.8),
        dict(player_id=11, name="Running Back", position="RB", team="DAL", adp=2.5),
        dict(player_id=13, name="First TE", position="TE", team="KC", adp=2.5),
    ]
    return io.BytesIO(json.dumps(dict(status="Success", meta=meta, players=players)).encode())


@patch("ff_dashboard.adp.urlopen")
class ADPTests(unittest.TestCase):
    def test_range_and_ranks(self, fetch):
        with TemporaryDirectory() as tmp:
            fetch.side_effect = [response(year) for year in range(2021, 2027)]
            self.assertEqual(main(["fetch-adp", "--start-year", "2021", "--end-year", "2026",
                                   "--data-dir", tmp]), 0)
            self.assertEqual(fetch.call_count, 6)
            for year, call in enumerate(fetch.call_args_list, 2021):
                self.assertEqual(call.args[0].full_url,
                                 f"https://fantasyfootballcalculator.com/api/v1/adp/ppr?position=all&teams=12&year={year}")
                path = Path(tmp) / "fantasyfootballcalculator" / f"adp_ppr_{year}.csv"
                with path.open() as source:
                    rows = list(csv.DictReader(source))
                self.assertEqual([r["ffc_player_id"] for r in rows], ["11", "13", "21"])
                self.assertEqual([r["positional_adp_rank"] for r in rows], ["1", "1", "2"])
                self.assertEqual(rows[-1]["adp_rank"], "3")
                self.assertEqual(rows[-1]["season"], str(year))

    def test_invalid_refresh_preserves_existing_csv(self, fetch):
        with TemporaryDirectory() as tmp:
            fetch.return_value = response()
            path, _ = save_season(2025, Path(tmp))
            original = path.read_bytes()
            for result in (response(2024), response(type="Non-PPR"), response(teams=8),
                           io.BytesIO(b"{}"), io.BytesIO(b"not JSON")):
                fetch.return_value = result
                with self.assertRaises(ValueError):
                    save_season(2025, Path(tmp))
                self.assertEqual(path.read_bytes(), original)

    def test_continue_after_error(self, fetch):
        with TemporaryDirectory() as tmp:
            fetch.side_effect = [TimeoutError(), response()]
            self.assertEqual(main(["fetch-adp", "--start-year", "2024", "--end-year", "2025",
                                   "--data-dir", tmp]), 1)
            self.assertTrue((Path(tmp) / "fantasyfootballcalculator/adp_ppr_2025.csv").exists())

    def test_fantasypros_csv_stays_offline(self, fetch):
        with TemporaryDirectory() as tmp:
            (Path(tmp) / "2025.csv").write_text("Rank,Player (Bye),POS,AVG,ESPN\n" + "".join(
                f"{i},Player {i} BAL (7),RB{i},{i}.5,{i}\n" for i in range(1, 151)))
            self.assertEqual(main(["fetch-adp", "--start-year", "2025", "--end-year", "2025",
                                   "--data-dir", tmp, "--csv-dir", tmp]), 0)
            fetch.assert_not_called()
            with (Path(tmp) / "fantasypros/adp_ppr_2025.csv").open() as source:
                row = next(csv.DictReader(source))
            self.assertEqual(row["team"], "BAL")
            self.assertEqual(row["espn_adp"], "1")

    def test_forbidden_then_offline_json(self, fetch):
        with TemporaryDirectory() as tmp:
            args = ["fetch-adp", "--start-year", "2025", "--end-year", "2025", "--data-dir", tmp]
            fetch.side_effect = HTTPError("url", 403, "Forbidden", {}, None)
            with patch("sys.stderr", new_callable=io.StringIO) as errors:
                self.assertEqual(main(args), 1)
                self.assertIn("--json-dir", errors.getvalue())
            self.assertEqual(fetch.call_args.args[0].get_header("Accept"), "application/json")
            export = Path(tmp) / "2025.json"
            export.write_bytes(response().read())
            self.assertEqual(main(args + ["--json-dir", tmp]), 0)
            path = Path(tmp) / "fantasyfootballcalculator/adp_ppr_2025.csv"
            original = path.read_bytes()
            export.write_bytes(response(2026).read())
            self.assertEqual(main(args + ["--json-dir", tmp]), 1)
            self.assertEqual(path.read_bytes(), original)
            fetch.assert_called_once()
