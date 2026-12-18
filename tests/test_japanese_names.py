"""アーティスト名の日本語表示のテスト。小さいCSVで、外部ネットワークなしで実行できる。"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps"))
sys.path.insert(0, str(ROOT / "tests"))

from music_app.data import JAPANESE_NAMES_CSV, apply_japanese_names, japanese_artists, load_japanese_names, prepare_catalog
from music_app.search import search_tracks
from test_music_app import COMEDY, fixture

NAMES = {"gen hoshino": "星野源", "lisa": "LiSA"}


class JapaneseNameTests(unittest.TestCase):
    def setUp(self):
        self.catalog = apply_japanese_names(prepare_catalog(fixture()), NAMES)

    def test_display_name_is_japanese_and_romaji_is_kept(self):
        song = self.catalog.tracks.set_index("track_id").loc[COMEDY]
        self.assertEqual(song.artists, "星野源")
        self.assertEqual(song.artists_romaji, "Gen Hoshino")
        hoshino = int(self.catalog.tracks.artists_romaji.eq("Gen Hoshino").sum())
        self.assertEqual(self.catalog.report["アーティスト名を日本語にした曲数"], hoshino)

    def test_both_names_can_be_searched(self):
        for query in ("星野源", "gen hoshino", "Ｇｅｎ　Ｈｏｓｈｉｎｏ"):
            self.assertIn(COMEDY, search_tracks(self.catalog.tracks, query).track_id.tolist(), query)

    def test_each_artist_is_replaced_and_unknown_names_stay(self):
        self.assertEqual(japanese_artists("Gen Hoshino;Someone Else", NAMES), "星野源;Someone Else")
        self.assertEqual(japanese_artists("Ben Woodward", NAMES), "Ben Woodward")

    def test_without_table_nothing_changes(self):
        plain = prepare_catalog(fixture())
        self.assertIs(apply_japanese_names(plain, {}), plain)

    def test_bundled_table_has_japanese_names(self):
        names = load_japanese_names(JAPANESE_NAMES_CSV)
        self.assertGreater(len(names), 300)
        self.assertEqual(names.get("gen hoshino"), "星野源")
        self.assertTrue(all(name.strip() for name in names.values()))


if __name__ == "__main__":
    unittest.main()
