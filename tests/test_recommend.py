"""ホームのおすすめ曲（検索履歴から選ぶ）と、ジャンルの並び順のテスト。"""
from pathlib import Path
import sys
import unittest

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps"))

from music_app.data import prepare_catalog
from music_app.genre_covers import cover_key, genre_order, genre_title
from music_app.recommend import recommend


def song(track_id, title, artist, genre, tempo, energy, popularity):
    return dict(track_id=track_id, track_name=title, artists=artist, album_name="Album", track_genre=genre,
                popularity=popularity, tempo=tempo, energy=energy, valence=.5, danceability=.5,
                acousticness=.2, instrumentalness=.1, speechiness=.05, duration_ms=180000)


def catalog():
    rows = []
    for i in range(30):  # 人気の高い洋楽（メタル）
        rows.append(song(f"metal-{i:02d}", f"Metal {i}", f"Band {i}", "metal", 170 + i, .95, 90 - i % 10))
    for i in range(30):  # 人気は低めの J-POP
        rows.append(song(f"jpop-{i:02d}", f"Jpop {i}", f"Singer {i}", "j-pop", 100 + i, .5, 40 + i % 10))
    rows.append(song("yoasobi-1", "Yoru ni Kakeru", "YOASOBI", "j-pop", 130, .55, 60))
    rows.append(song("yoasobi-2", "Gunjo", "YOASOBI", "j-pop", 128, .55, 58))
    return prepare_catalog(pd.DataFrame(rows)).tracks


class RecommendTests(unittest.TestCase):
    def setUp(self):
        self.tracks = catalog()

    def test_no_history_shows_twenty_popular_songs(self):
        songs, personal = recommend(self.tracks, [])
        self.assertFalse(personal)
        self.assertEqual(len(songs), 20)
        self.assertTrue(songs.track_id.str.startswith("metal").all())

    def test_search_word_changes_recommendations(self):
        songs, personal = recommend(self.tracks, [{"kind": "search", "text": "YOASOBI"}])
        self.assertTrue(personal)
        self.assertEqual(len(songs), 20)
        self.assertEqual(songs.track_id.nunique(), 20)
        self.assertNotIn("yoasobi-1", set(songs.track_id))  # 検索で見つかった曲そのものは出さない
        self.assertTrue(songs.head(10).genres.eq("j-pop").all())

    def test_picked_song_is_used_and_latest_history_wins(self):
        history = [{"kind": "search", "text": "YOASOBI"},
                   {"kind": "pick", "track_id": "metal-05", "text": "Metal 5", "artists": "Band 5"}]
        songs, personal = recommend(self.tracks, history)
        self.assertTrue(personal)
        self.assertEqual(songs.iloc[0].genres, "metal")
        self.assertNotIn("metal-05", set(songs.track_id))

    def test_unknown_history_falls_back_to_popular(self):
        songs, personal = recommend(self.tracks, [{"kind": "search", "text": "見つからない言葉"}])
        self.assertFalse(personal)
        self.assertEqual(len(songs), 20)


class GenreOrderTests(unittest.TestCase):
    def test_major_genres_come_first_then_the_rest(self):
        order = genre_order(["ska", "rock", "acoustic", "j-pop", "zzz", "anime"])
        self.assertEqual(order, ["j-pop", "rock", "anime", "acoustic", "ska", "zzz"])

    def test_titles_and_keys(self):
        self.assertEqual(genre_title("j-pop"), "J-Pop")
        self.assertEqual(genre_title("hip-hop"), "Hip-Hop")
        self.assertEqual(genre_title("r-n-b"), "R&B")
        self.assertEqual(cover_key("j-pop"), "cover0")
        self.assertEqual(cover_key("hip-hop"), "genre_hip_hop")

    def test_every_genre_has_its_own_picture(self):
        from xml.dom.minidom import parseString
        from urllib.parse import unquote
        from music_app.genre_art import genre_art
        from music_app.genre_names import GENRE_JA
        for genre in [*GENRE_JA, "unknown-genre"]:
            css = genre_art(genre)
            url = css.split('url("', 1)[1].split('")', 1)[0]
            self.assertTrue(url.startswith("data:image/svg+xml,"))
            self.assertNotIn('"', url)  # CSS の url("...") を壊さない
            self.assertNotIn("#", url)
            parseString(unquote(url.split(",", 1)[1]))  # 正しいSVGになっている


if __name__ == "__main__":
    unittest.main()
