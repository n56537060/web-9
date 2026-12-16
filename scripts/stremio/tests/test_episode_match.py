import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "import"))
from episode_match import SeriesIndex
from import_releases import enrich


class Matching(unittest.TestCase):
    def match(self, paths, episodes=(), source="Test", ref=1):
        index = SeriesIndex()
        index.add(dict(id=1, title="Test", kind="seriál"))
        for season, number, name in episodes:
            index.add(dict(series_id=1, season=season, episode=number, title=name))
        index.finish()
        files = [dict(file_index=i, path=p + ".mkv") for i, p in enumerate(paths)]
        index.match(enrich(dict(csfd_ids=[ref], files=files, title=source)))
        self.assertEqual([x["file_index"] for x in files], list(range(len(paths))))
        return [[(c["season"], c["episode"]) for c in f["codes"]] for f in files]

    def test_pack_range_and_file_order(self):
        eps = [(1, n, "Díl " + str(n)) for n in range(1, 21)]
        self.assertEqual(self.match(["Test.E06.1080p", "E01"], eps, "Test 1.- 2. serie"),
                         [[(1, 6)], [(1, 1)]])

    def test_partial_and_absent_metadata(self):
        self.assertEqual(self.match(["E01", "bonus/E02", "E137", "sample", "DVD/VIDEO_TS/01"]),
                         [[(1, 1)], [], [(1, 137)], [], []])

    def test_duplicates_and_existing_codes(self):
        self.assertEqual(self.match(["S01E03", "03", "E02", "02", "E01-E02"]),
                         [[(1, 3)], [], [], [], []])

    def test_multiple_seasons_and_misspelling(self):
        eps = [(1, 1, "Návrat domů"), (2, 1, "Konec příběhu")]
        self.assertEqual(self.match(["E01", "Konec priběhuu", "Season 1/01"], eps),
                         [[], [(2, 1)], [(1, 1)]])

    def test_conflict_and_unknown_number(self):
        eps = [(1, 1, "Návrat domů"), (1, 2, "Konec příběhu")]
        self.assertEqual(self.match(["E02 Návrat domů", "E03", "E01"], eps), [[], [], [(1, 1)]])

    def test_repeated_prefix_only(self):
        self.assertEqual(self.match(["vaz12", "vaz13", "vaz14", "abc15"]),
                         [[(1, 12)], [(1, 13)], [(1, 14)], []])

    def test_unrelated_reference(self):
        self.assertEqual(self.match(["E01"], ref=42), [[]])


if __name__ == "__main__":
    unittest.main()
