import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root / "import"), str(root.parent)]
from online import attach


class OnlineTest(unittest.TestCase):
    def link(self, name):
        row = dict(title_id=42, title="Test", sources=[
            dict(season=s, episode=1) for s in [1, 2]])
        index = SimpleNamespace(episodes={42: {(1,1): "První pohádka", (2,1): "Vánoční příběh"}})
        attach(row, {42: {(123,720): (name, "https://example.com")}}, index)
        return [s["season"] for s in row["sources"] if s.get("online")]

    def test_only_matching_episode(self):
        self.assertEqual(self.link("Test S02E01"), [2])
        self.assertEqual(self.link("Test - První pohádka (E01)"), [1])
        self.assertEqual(self.link("Test E01"), [])
        self.assertEqual(self.link("Test S02E03"), [])
        self.assertEqual(self.link("Test S01E01 Trailer"), [])
