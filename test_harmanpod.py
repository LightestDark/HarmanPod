import tempfile, unittest
from pathlib import Path
import numpy as np
import harmanpod as hp

class Tests(unittest.TestCase):
    def test_unity_and_bypass(self):
        x = np.random.default_rng(1).uniform(-1, 1, 1000)
        np.testing.assert_array_equal(hp.process(x, [], 0), x)
        np.testing.assert_allclose(hp.process(x, hp.k5_bands(0, 0), 0), x, atol=1e-9)

    def test_filter_gains(self):
        for g in (-10, 6):
            self.assertAlmostEqual(hp.response([hp.band("peak", 1000, g, 2)], [1000])[0], g, 6)
            self.assertAlmostEqual(hp.response([hp.band("lowshelf", 150, g)], [0])[0], g, 6)
            self.assertAlmostEqual(hp.response([hp.band("highshelf", 6000, g)], [23999])[0], g, 2)

    def test_clipping_prevention(self):
        b = [hp.band("peak", 1000, 8, 2)]
        x = np.sin(2 * np.pi * 1000 * np.arange(48000) / hp.FS)
        self.assertGreater(np.abs(hp.process(x, b, 0)).max(), 1)
        self.assertLess(np.abs(hp.process(x, b, hp.preamp_db(b))).max(), 1)

    def test_preset_reload_and_rejection(self):
        with tempfile.TemporaryDirectory() as d:
            b = hp.k5_bands(3, -2)
            hp.save_preset(f"{d}/p", b)
            p = hp.load_preset(f"{d}/p.json")
            self.assertEqual(p["bands"], b)
            p["bands"][0]["gain_db"] = 40
            with self.assertRaises(ValueError):
                hp.check_preset(p)

    def test_bad_csv(self):
        rows = [f"{f},0" for f in np.geomspace(20, 20000, 12)]
        bad = (["x,y"] + rows, ["frequency_hz,db"] + rows[::-1], ["frequency_hz,db"] + rows[:5],
               ["frequency_hz,db"] + rows[:-1] + ["20000,nan"], ["frequency_hz,db"] + rows + ["a,b"])
        with tempfile.TemporaryDirectory() as d:
            for lines in bad:
                Path(d, "a.csv").write_text("\n".join(lines))
                with self.assertRaises(ValueError):
                    hp.load_csv(Path(d, "a.csv"))

if __name__ == "__main__":
    unittest.main()
