import csv
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ff_dashboard.nflverse import refresh

SAMPLE = b"""season,season_type,week,position,player_id,fantasy_points_ppr,targets
2021,REG,17,TE,a,-1,1
2021,REG,1,TE,b,0,0
2021,REG,1,WR,c,10,4
2021,REG,18,TE,a,5,3
2021,POST,1,TE,a,2,2
"""


class ImportTests(unittest.TestCase):
    @patch("ff_dashboard.nflverse.urlopen")
    def test_refresh(self, download):
        with TemporaryDirectory() as tmp:
            download.return_value = io.BytesIO(SAMPLE)
            refresh(2021, Path(tmp))
            path = Path(tmp) / "te_2021.csv"
            with path.open() as source:
                rows = list(csv.DictReader(source))
            self.assertEqual([(r["player_id"], r["fantasy_points_ppr"], r["targets"])
                              for r in rows], [("b", "0", "0"), ("a", "-1", "1")])
            original = path.read_bytes()
            download.return_value = io.BytesIO(b"unavailable")
            with self.assertRaises(ValueError):
                refresh(2021, Path(tmp))
            self.assertEqual(path.read_bytes(), original)
