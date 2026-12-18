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

    def test_numbers_inside_episode_titles(self):
        titles = [(2, n, f"Rychlá rota zasahuje část {n}.") for n in range(1, 6)]
        paths = [f"2.řada/díl {n} Rychlá rota zasahuje část {n}" for n in range(1, 6)]
        self.assertEqual(self.match(paths, titles), [[(2, n)] for n in range(1, 6)])
        self.assertEqual(self.match([paths[0], paths[0]], titles), [[], []])
        self.assertEqual(self.match(["2.řada/díl 4 Rychlá rota zasahuje část 1"], titles), [[]])
        self.assertEqual(self.match(["díl 14 Velký útěk část 2"], [(1, 14, "Velký útěk část 2")]), [[(1, 14)]])

    def test_exact_episode_title_after_shortened_series_name(self):
        titles = [(1, 1, "Jak nechala stát myslivce Mušku v lese"), (1, 2, "Jak potkala Beránka Kudrnu")]
        files = ["Víla Amálka (01) Jak nechala stát myslivce Mušku v lese",
                 "Víla Amálka (02) Jak potkala Beranka Kudrnu"]
        self.assertEqual(self.match(files, titles), [[(1, 1)], [(1, 2)]])
        self.assertEqual(self.match([files[0].replace("(01)", "(02)")], titles), [[]])
        self.assertEqual(self.match([files[0], files[0]], titles), [[], []])
        self.assertEqual(self.match([files[1]], titles + [(2, 2, titles[1][2])]), [[]])
        self.assertEqual(self.match(["Víla Amálka (01) Jak nechala stát"], titles), [[]])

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

    def linked(self, paths, seasons=(8, 8), labels=("Začátek cesty", "Dlouhý návrat")):
        index = SeriesIndex()
        for i, (season, title) in enumerate(zip(seasons, labels)):
            index.add(dict(parent_id=2, series_id=1, season=season, episode=91+i, title=title))
        index.add(dict(id=1, title="Test", kind="seriál"))
        index.add(dict(id=2, title="Cesty", series_id=1, kind="série"))
        index.finish()
        files = [dict(path=p+".mkv", file_index=i) for i, p in enumerate(paths)]
        index.match(enrich(dict(csfd_ids=[2], title="Test", files=files)))
        return [f["codes"] for f in files]

    def test_child_season_and_local_episode_numbers(self):
        self.assertEqual(self.linked(["S01/S01E01_Zacatek cesty!", "S01E02 Dlouhý návrat",
                                      "S01E03", "S08E93", "S01E04-E05"]),
                         [[dict(season=8, episode=91)], [dict(season=8, episode=92)],
                          [], [dict(season=8, episode=93)], []])

    def test_unresolved_or_duplicate_names(self):
        self.assertEqual(self.linked(["S01E01"], (7, 8)), [[]])
        self.assertEqual(self.linked(["S01E01 Návrat domů"], labels=("Návrat domů",)*2), [[]])
        self.assertEqual(self.linked(["S21E16"], ()), [[dict(season=21, episode=16)]])

    def ranges(self, nums, first=""):
        index = SeriesIndex()
        index.add(dict(id=1, title="Test", kind="seriál"))
        index.add(dict(id=2, title="Test - Zima", series_id=1, kind="série"))
        for n in range(1,8):
            index.add(dict(parent_id=2, series_id=1, season=3, episode=n, title="Začátek cesty" if n==1 else f"Epizoda {n}"))
        index.finish()
        def pack(s, numbers, label=""):
            return enrich(dict(csfd_ids=[2], title="Test", files=[
                dict(path=f"S{s:02}E{n:02} {label if n==1 else ''}.mkv") for n in numbers]))
        row = pack(9, nums, first)
        index.plan_ranges([pack(8,[1,2]), pack(8,[2,4]),row])
        index.match(row)
        return row["files"]

    def test_ranges_preserve_gaps_and_ignore_overlap(self):
        files = self.ranges([1,2,3])
        self.assertEqual([f["codes"][0]["episode"] for f in files], [5,6,7])
        self.assertTrue(all(f["match_method"]=="range" for f in files))

    def test_conflicting_title_blocks_group_inference(self):
        files = self.ranges([1,2,3], "Začátek cesty")
        self.assertEqual(files[0]["codes"], [dict(season=3,episode=1)])
        self.assertFalse(any(f["codes"] for f in files[1:]))
        self.assertFalse(any(f["codes"] for f in self.ranges([1,2,3,4])))

    def test_root_anchors_and_absolute_tail(self):
        index = SeriesIndex()
        index.add(dict(id=1, title="Test", kind="seriál"))
        labels = ["První cesta", "Návrat domů", "Pátý pokus", "Velký závod", "Druhý pokus"]
        for n in range(101,111):
            title = labels[n-101] if n <= 105 else f"Episode {n}"
            index.add(dict(series_id=1, season=1, episode=n, title=title))
        index.finish()

        def pack(paths):
            return enrich(dict(csfd_ids=[1], title="Test", files=[
                dict(path=p+".mkv", file_index=i) for i,p in enumerate(paths)]))
        def tail(nums):
            return pack([f"Test - {n} - Unknown" for n in nums])

        paths = [f"S02E{i+1} {labels[n]}" for i,n in enumerate([0,2,1,3,4])]
        index.plan_ranges([tail(range(106,111)), pack(paths)])
        row = pack(paths)
        index.match(row)
        self.assertEqual([f["codes"][0]["episode"] for f in row["files"]], [101,103,102,104,105])
        row = tail([106,107,108,108,109,110])
        index.match(row)
        self.assertEqual([f["codes"][0]["episode"] for f in row["files"]], [106,107,108,108,109,110])
        index.episodes[1][2,1] = "Another season"
        for nums in ([106,107,108,110,110], [105,106,107,108,109]):
            row = tail(nums)
            index.match(row)
            self.assertFalse(any(f["codes"] for f in row["files"]))
        another = pack([f"S02E{i+1}" for i in range(5)])
        index.match(another)
        self.assertTrue(all(f["codes"][0]["season"] == 2 for f in another["files"]))

    def test_root_does_not_infer_across_gaps_or_duplicate_targets(self):
        eps = [(1,i+5,name) for i,name in enumerate(["První cesta","Návrat domů","Velký závod","Další cesta"],1)]
        group = ["S02E01 První cesta","S02E02 Návrat domů","S02E03 Velký závod"]
        for last in ("S02E05", "S02E04 Velký závod"):
            self.assertEqual(self.match(group+[last],eps), [[(2,1)],[(2,2)],[(2,3)],[(2,int(last[5]))]])

    def test_unrelated_reference(self):
        self.assertEqual(self.match(["E01"], ref=42), [[]])

    def test_numbered_pack_across_seasons_with_extra_and_repeated_titles(self):
        titles = [(1, 1, "Tapety"), (1, 2, "Sekačka"), (1, 3, "Dílna"),
                  (2, 1, "Závod"), (2, 2, "Sekačka"), (2, 3, "Konec")]
        names = ["Předfilm", "Tapety", "Sekacka", "Dílna", "Závod", "Sekačka", "Konec"]
        files = [f"Test - 1x{n:02} - {name}" for n, name in enumerate(names, 1)]
        self.assertEqual(self.match(files[::-1], titles),
                         [[(2, 3)], [(2, 2)], [(2, 1)], [(1, 3)], [(1, 2)], [(1, 1)], []])

    def test_cannot_move_a_second_copy_onto_an_occupied_season(self):
        titles = [(1, 1, "První"), (1, 2, "Druhý"), (2, 1, "Třetí"), (2, 2, "Čtvrtý")]
        files = ["A/S01E01 První", "A/S01E02 Druhý", "B/S02E01 První", "B/S02E02 Druhý"]
        self.assertEqual(self.match(files, titles), [[(1, 1)], [(1, 2)], [(2, 1)], [(2, 2)]])

    def test_single_conflict_cannot_shift_a_pack(self):
        titles = [(1, 1, "Začátek"), (1, 2, "Výlet"), (1, 3, "Cesta")]
        files = ["Test S01E01 Výlet", "Test S01E02 Jiný výlet", "Test S01E03 Cesta"]
        self.assertEqual(self.match(files, titles), [[(1, 1)], [(1, 2)], [(1, 3)]])

    def test_parody_cannot_supply_original_series_episodes(self):
        files = ["S01 E01 Hrnčíři", "S02 E01 Automat"]
        self.assertEqual(self.match(files, source="Test - Parodie (2013 - 2015)"), [[], []])
        self.assertEqual(self.match(files, source="Test - ParodieXYZ"), [[(1, 1)], [(2, 1)]])
        self.assertEqual(self.match(["S01E01 Parodie"], source="Test"), [[(1, 1)]])

    def test_closed_swap_even_for_two_files(self):
        titles = [(1, 1, "První cesta"), (1, 2, "Velký závod")]
        self.assertEqual(self.match(["S01E01 Velký závod", "S01E02 První cesta"], titles),
                         [[(1, 2)], [(1, 1)]])
        self.assertEqual(self.match(["S01E01 Jiný velký závod", "S01E02 První cesta"], titles),
                         [[(1, 1)], [(1, 2)]])

    def test_no_whole_folder_shift_from_single_hit(self):
        titles = [(1, n, f"Závod číslo {n}") for n in range(1, 6)]
        self.assertEqual(self.match(["S01E01 Závod číslo 3", "S01E02", "S01E03"], titles),
                         [[(1, 1)], [(1, 2)], [(1, 3)]])

    def test_numbered_pack_preserves_titles_and_season_break(self):
        titles = [(1, 1, "Hajimari"), (1, 2, "Owari"), (2, 1, "V pasti"), (2, 2, "Návrat domů")]
        paths = ["04 Návrat domů", "01 Hop v pasti", "03 V pasti", "02 Výlet"]
        self.assertEqual(self.match(paths, titles), [[(2, 2)], [(1, 1)], [(2, 1)], [(1, 2)]])
        self.assertEqual(self.match(paths[:-1], titles)[1], [])

    def test_named_predecessor_uses_maxima_not_counts(self):
        index = SeriesIndex()
        index.add(dict(id=1, title="Test", kind="seriál"))
        index.add(dict(id=2, title="Test - Zima", series_id=1, kind="série", aliases=["Winter"], season=3))
        for n in range(1, 8):
            index.add(dict(parent_id=2, series_id=1, season=3, episode=n, title=f"Episode {n}"))
        index.finish()

        def pack(ref, local, numbers, label):
            return enrich(dict(csfd_ids=[ref], title=label, files=[
                dict(path=f"S{local:02}E{n:02}.mkv") for n in numbers]))

        def batches():
            return [pack(1, 7, [1, 3], "Test Winter"), pack(2, 8, [1, 2], "Test"),
                    pack(2, 9, [1, 2], "Test")]

        index.plan_ranges(reversed(batches()))
        rows = batches()
        for row in rows:
            index.match(row)
        self.assertEqual([f["codes"] for row in rows for f in row["files"]],
                         [[dict(season=3, episode=n)] for n in [1, 3, 4, 5, 6, 7]])

    def test_combine_short_releases_with_unique_boundaries(self):
        index = SeriesIndex()
        index.add(dict(id=1, title="Test", kind="seriál"))
        labels = ["První cesta", "Druhý krok", "Další výlet", "Cesta domů", "Závěrečný den"]
        for n, title in enumerate(labels, 1):
            index.add(dict(series_id=1, season=1, episode=n, title=title))
        for local in (3, 5):
            for n in (1, 2):
                index.add(dict(series_id=1, season=local, episode=n, title=f"Episode {n}"))
        index.finish()

        def pack(local, names):
            return enrich(dict(csfd_ids=[1], title=f"Test S{local}", files=[
                dict(path=f"S{local}E{n} {name}.mkv") for n, name in enumerate(names, 1)]))

        def numbered(local, names):
            return enrich(dict(csfd_ids=[1], title=f"Test S{local}", files=[
                dict(path=f"{n:02}.{name}.avi") for n, name in enumerate(names, 1)]))

        # File names without SxxExx still supply boundaries in the planning pass.
        index.plan_ranges([numbered(3, labels[:2]), pack(4, [""]), numbered(5, labels[3:])])
        row = pack(4, [""])
        index.match(row)
        self.assertEqual(row["files"][0]["codes"], [dict(season=1, episode=3)])
        self.assertEqual(row["files"][0]["match_method"], "combined")
        index.plan_ranges([pack(3, labels[:2]), pack(4, [""])])
        row = pack(4, [""])
        index.match(row)
        self.assertEqual(row["files"][0]["codes"], [dict(season=4, episode=1)])

    def test_series_alias_and_swapped_reference(self):
        index = SeriesIndex()
        index.add(dict(id=1, title="Test", kind="seriál"))
        index.add(dict(id=2, title="Test - Zima", series_id=1, kind="série", aliases=["Winter"], season=1))
        labels = ["První cesta", "Druhý krok", "Další výlet", "Cesta domů"]
        for n, title in enumerate(labels, 1):
            index.add(dict(series_id=1, season=1, episode=n, title=title))
        index.finish()

        def pack(label, names):
            return enrich(dict(csfd_ids=[1], title=label, files=[
                dict(path=f"S3E{n} {name}.mkv") for n, name in enumerate(names, 1)]))

        index.plan_ranges([pack("Test", [labels[i] for i in [0,2,1,3]]),
                           pack("Test Winter", [""]*4), pack("Test Wintertime", [""]*4)])
        row = pack("Test Winter", [""]*4)
        index.match(row)
        self.assertEqual([f["codes"] for f in row["files"]],
                         [[dict(season=1, episode=1)], [], [], [dict(season=1, episode=4)]])
        other = pack("Test Wintertime", [""]*4)
        index.match(other)
        self.assertTrue(all(f["codes"][0]["season"] == 3 for f in other["files"]))


    def test_permutation_with_no_fixed_position_and_alternate_title(self):
        titles = [(1, 1, "Návrat domů"), (1, 2, "První cesta"), (1, 3, "Velký závod")]
        paths = ["S01E01 Vyprávění (Prvni cesta)", "S01E02 Velký závod", "S01E03 Návrat domů"]
        self.assertEqual(self.match(paths, titles), [[(1, 2)], [(1, 3)], [(1, 1)]])

    def test_unresolved_substring_does_not_confirm_a_sequence(self):
        titles = [(1, 1, "Hajimari"), (1, 2, "Owari"), (2, 1, "V pasti"), (2, 2, "Návrat domů")]
        paths = ["04 Návrat domů", "01 Hop v pasti", "03 Neznámý díl", "02 Výlet"]
        self.assertEqual(self.match(paths, titles)[1], [])

    def test_duplicate_number_cannot_fill_series(self):
        titles = [(1, 1, "Hajimari"), (1, 2, "Owari"), (2, 1, "V pasti"), (2, 2, "Návrat domů")]
        paths = ["01 Výlet", "02 Začínáme", "02 Další výlet", "04 Návrat domů"]
        self.assertEqual(self.match(paths, titles)[0], [])


    def test_linked_pack_with_one_trailing_extra(self):
        index = SeriesIndex()
        index.add(dict(id=1, title="Test", kind="seriál"))
        index.add(dict(id=2, series_id=1, title="Test - AB&C", kind="série", season=2))
        for n in range(1, 4):
            index.add(dict(series_id=1, parent_id=2, season=2, episode=n, title=f"Part {n}"))
        index.finish()

        def run(title, numbers):
            row = enrich(dict(csfd_ids=[2], title=title, files=[
                dict(path=f"Test - S09E{n:02}.mkv") for n in numbers]))
            index.match(row)
            return [f["codes"] for f in row["files"]]

        self.assertEqual(run("Test S9 AB&C", [1, 2, 3, 4]),
                         [[dict(season=2, episode=n)] for n in range(1, 4)] + [[]])
        self.assertFalse(any(run("Test S9 AB&C", [1, 3, 4])))
        self.assertFalse(any(run("Test S9 Other", [1, 2, 3, 4])))

    def test_aliases_confirm_intervals_without_replacing_primary_titles(self):
        index = SeriesIndex()
        index.add(dict(id=1, title="Test", kind="seriál"))
        for n, label in enumerate(["First voyage", "New world", "Last call"], 1):
            index.add(dict(series_id=1, season=2, episode=n, title=f"Původní {n}", aliases=[label]))
        index.finish()

        def run(labels):
            row = enrich(dict(csfd_ids=[1], title="Test S9", files=[
                dict(path=f"Test - {700+n} - AB{n:03} - {label} [DVD].mkv")
                for n, label in enumerate(labels, 1)]))
            index.match(row)
            return [f["codes"] for f in row["files"]]

        self.assertEqual(run(["First voyage", "Unknown", "Last call"]),
                         [[dict(season=2, episode=n)] for n in range(1, 4)])
        self.assertEqual(index.episodes[1][2, 1], "Původní 1")
        self.assertFalse(any(run(["Last call", "Unknown", "First voyage"])))
        index.aliases[1][2, 2] = ["First voyage"]
        self.assertFalse(any(run(["First voyage", "Unknown", "Last call"])))


if __name__ == "__main__":
    unittest.main()
