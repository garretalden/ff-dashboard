import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from ff_dashboard.te_plot import generate, season_rows


class PlotTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.adp = self.root / "fantasyfootballcalculator/adp_ppr_2025.csv"
        self.stats = self.root / "nflverse/te_2025.csv"
        self.adp.parent.mkdir()
        self.stats.parent.mkdir()
        self.adp.write_text("season,position,player_name,ffc_player_id,adp,positional_adp_rank\n"
                            "2025,TE,T.J. Sample Jr.,1,32.6,4\n2025,TE,Absent,2,45.1,5\n")
        self.stats.write_text("season,season_type,week,position,player_id,player_display_name,fantasy_points_ppr\n"
                              + "".join(f"2025,REG,{w},TE,x,TJ Sample,0.1\n" for w in range(1, 19)))

    def test_join_and_outputs(self):
        rows, missing = season_rows(self.root, 2025)
        self.assertEqual(rows[0]["ppr_points"], "1.7")
        self.assertEqual(rows[0]["adp"], "32.6")
        self.assertEqual(missing[0]["player_name"], "Absent")
        generate([2025], self.root, self.root)
        self.assertIn("Absent", (self.root / "unmatched.csv").read_text())
        self.assertNotIn("Absent", (self.root / "index.html").read_text())

    def test_ambiguous_and_zero(self):
        with self.stats.open("a") as f:
            f.write("2025,REG,1,TE,y,TJ Sample,1\n2025,REG,1,TE,z,Absent,0\n")
        rows, missing = season_rows(self.root, 2025)
        self.assertEqual(rows[0]["ppr_points"], "0")
        self.assertEqual(missing[0]["reason"], "Ambiguous name")

    def test_duplicate_and_incomplete(self):
        raw = self.stats.read_text()
        self.stats.write_text(raw + raw.splitlines()[1])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            season_rows(self.root, 2025)
        self.stats.write_text(raw.replace(",17,", ",18,"))
        with self.assertRaisesRegex(ValueError, "Missing weeks.*17"):
            season_rows(self.root, 2025)
