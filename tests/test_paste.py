"""Tunebat の曲ページを貼り付けて曲を追加する機能（小林担当）のテスト。
fixtures/tunebat_page.txt は、実際の Tunebat の曲ページを選択してコピーしたときの文章（先頭部分）。"""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps"))
sys.path.insert(0, str(ROOT / "tests"))

from music_app.data import prepare_catalog
from music_app.paste import STATE_KEY, add_user_tracks, find_existing, parse_tunebat_text, spotify_id_from
from test_music_app import COMEDY, fixture

PAGE = (ROOT / "tests/fixtures/tunebat_page.txt").read_text(encoding="utf-8")
URL = "https://tunebat.com/Info/All-I-Want-for-Christmas-Is-You-Mariah-Carey/0bYg9bo50gSsH3LtXe2SQn"


def test_reads_a_copied_tunebat_page():
    row = parse_tunebat_text(PAGE)
    assert (row["artists"], row["track_name"], row["album_name"]) == ("Mariah Carey", "All I Want for Christmas Is You", "Merry Christmas")
    assert (row["tempo"], row["popularity"], row["key"], row["mode"], row["camelot"]) == (150, 91, 7, 1, "9B")
    assert (row["energy"], row["danceability"], row["valence"]) == (0.63, 0.34, 0.35)  # 0〜100 → 0〜1
    assert (row["acousticness"], row["instrumentalness"], row["speechiness"]) == (0.16, 0.0, 0.04)
    assert (row["duration_ms"], row["loudness"]) == (242000, -7)
    assert row["track_id"].startswith("tb-") and len(row["track_id"]) == 22


def test_recommendation_list_below_is_ignored():
    """下のおすすめ曲（Michael Bublé など）の値で上書きしない。"""
    row = parse_tunebat_text(PAGE)
    assert row["tempo"] == 150 and row["track_name"] == "All I Want for Christmas Is You"


def test_page_address_gives_the_spotify_id():
    assert spotify_id_from(URL) == "0bYg9bo50gSsH3LtXe2SQn"
    assert spotify_id_from("https://open.spotify.com/intl-ja/track/0bYg9bo50gSsH3LtXe2SQn?si=x") == "0bYg9bo50gSsH3LtXe2SQn"
    assert parse_tunebat_text(PAGE, URL)["track_id"] == "0bYg9bo50gSsH3LtXe2SQn"


def test_flat_and_translated_labels():
    """項目名と値の間に空行がない・小文字・自動翻訳の日本語でも読める。"""
    text = "\n".join(["米津玄師", "Lemon", "B major", "キー", "87", "BPM", "4:16", "長さ", "83", "人気", "47",
                      "エネルギー", "52", "ダンス性", "29", "幸福"])
    row = parse_tunebat_text(text)
    assert (row["artists"], row["track_name"], row["key"], row["mode"], row["tempo"], row["valence"]) == \
        ("米津玄師", "Lemon", 11, 1, 87, 0.29)
    assert parse_tunebat_text(text.replace("B major", "C♯ minor"))["key"] == 1
    assert parse_tunebat_text(text.replace("B major", "B♭ Minor"))["key"] == 10


@pytest.mark.parametrize("text, message", [
    ("", "空です"),
    ("Kenshi Yonezu\nLemon\n87 BPM", "曲の情報が見つかりませんでした"),
    ("A\nB\nG Major\nKey\n150\nBPM\n91\nPopularity", "Energy"),
    ("A\nB\nG Major\nKey\n150\nBPM\n91\nPopularity\n0\nEnergy\n0\nDanceability\n0\nHappiness", "解析データがない"),
    ("A\nB\nG Major\nKey\n150\nBPM\n191\nPopularity\n1\nEnergy\n1\nDanceability\n1\nHappiness", "0〜100"),
])
def test_explains_what_went_wrong(text, message):
    with pytest.raises(ValueError, match=message):
        parse_tunebat_text(text)


def test_added_song_joins_the_catalog_once():
    catalog = prepare_catalog(fixture())
    row = parse_tunebat_text(PAGE)
    added = add_user_tracks(catalog, [row])
    assert len(added.tracks) == len(catalog.tracks) + 1
    new = added.tracks.loc[added.tracks.track_id.eq(row["track_id"])].iloc[0]
    assert new.data_sources == "Tunebat（貼り付け）" and new.tempo == 150
    assert len(added.genre_rows) == len(catalog.genre_rows)  # ジャンル比較の集計には入れない
    assert len(add_user_tracks(added, [row]).tracks) == len(added.tracks)  # 2回追加しても1曲


def test_song_already_in_data_is_found():
    catalog = prepare_catalog(fixture())
    comedy = catalog.tracks.loc[catalog.tracks.track_id.eq(COMEDY)].iloc[0]
    row = parse_tunebat_text(PAGE)
    assert find_existing(catalog.tracks, row) is None
    row.update(track_name=comedy.track_name, artists=comedy.artists)
    assert find_existing(catalog.tracks, row) == COMEDY


class PastePageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        path = Path(self.temporary.name) / "tracks.csv"
        fixture().to_csv(path, index=False)
        self.environment = patch.dict(os.environ, {"SPOTIFY_DATASET_PATH": str(path)})
        self.environment.start()

    def tearDown(self):
        self.environment.stop()
        self.temporary.cleanup()

    def app(self, page="pages/曲の検索・選択.py"):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file(str(ROOT / "apps/main.py"), default_timeout=60).run()
        app.switch_page(page).run()
        self.assertFalse(app.exception)
        return app

    def test_search_without_results_shows_the_way_to_add(self):
        app = self.app()
        app.text_input(key="_search_query").set_value("no such song at all").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.button(key="_search_add_song").label, "曲を追加する方法を見る")

    def test_sidebar_paste_adds_and_selects_the_song(self):
        app = self.app()
        self.assertIn("調べたい曲がなかった場合は", [e.label for e in app.sidebar.expander])
        app.text_area(key="_side_paste_text").set_value(PAGE).run()
        app.button(key="_side_paste_read").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.text_input(key="_side_paste_title").value, "All I Want for Christmas Is You")
        app.button(key="_side_paste_add").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.session_state[STATE_KEY]), 1)
        self.assertEqual(app.session_state["selected_track"]["track_name"], "All I Want for Christmas Is You")
        # 検索でも見つかる
        app.text_input(key="_search_query").set_value("christmas").run()
        self.assertTrue(any(b.key and b.key.startswith("_pick_tb-") for b in app.button))

    def test_bad_paste_shows_a_message(self):
        app = self.app()
        app.text_area(key="_side_paste_text").set_value("こんにちは").run()
        app.button(key="_side_paste_read").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(any("曲の情報が見つかりませんでした" in e.value for e in app.error))

    def test_guide_page_shows_steps_link_and_paste_box(self):
        app = self.app("pages/曲を追加する.py")
        self.assertEqual(app.title[0].value, "調べたい曲がなかった場合は")
        self.assertEqual(len([h for h in app.get("html") if "data:image/svg+xml" in h.proto.body]), 5)
        self.assertIsNotNone(app.text_area(key="_page_paste_text"))
        app.text_area(key="_page_paste_text").set_value(PAGE).run()
        self.assertFalse([w for w in app.text_input if w.key == "_page_paste_url"])  # アドレス欄はない
        app.button(key="_page_paste_read").click().run()
        app.button(key="_page_paste_add").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(app.session_state["selected_track_id"].startswith("tb-"))


def test_long_text_below_recommendations_is_dropped():
    """おすすめ曲より下に大量の文章があっても、同じ結果になる（重くならない）。"""
    long_page = PAGE + "\n" + "おすすめの曲 ノイズ\n" * 50000
    assert parse_tunebat_text(long_page) == parse_tunebat_text(PAGE)


def test_added_tracks_can_be_saved_and_loaded():
    from music_app.paste import MAX_PASTE_CHARS, added_tracks_json, load_added_tracks
    row = parse_tunebat_text(PAGE)
    saved = added_tracks_json([row])
    assert load_added_tracks(saved)[0]["track_name"] == row["track_name"]
    assert MAX_PASTE_CHARS >= len(PAGE)
    with pytest.raises(ValueError, match="読み込めませんでした"):
        load_added_tracks("これはJSONではありません")
    with pytest.raises(ValueError, match="読み込めませんでした"):
        load_added_tracks('[{"a": 1}]')


def test_spotify_search_link_for_songs_without_id():
    from music_app.similar import spotify_search_url
    assert spotify_search_url("Lemon 米津玄師").startswith("https://open.spotify.com/search/Lemon%20")
