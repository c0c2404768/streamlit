"""トップページ（apps/main.py）のテスト。小さいCSVで、外部ネットワークなしで実行できる。"""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps"))
sys.path.insert(0, str(ROOT / "tests"))

from test_music_app import COMEDY, fixture


class HomePageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name) / "songs.csv"
        fixture().to_csv(self.path, index=False)
        self.environment = patch.dict(os.environ, {"SPOTIFY_DATASET_PATH": str(self.path)})
        self.environment.start()

    def tearDown(self):
        self.environment.stop()
        self.temporary.cleanup()

    def app(self):
        from streamlit.testing.v1 import AppTest
        return AppTest.from_file(str(ROOT / "apps/main.py"), default_timeout=60)

    def test_unselected_home_shows_guide_and_data(self):
        app = self.app().run()
        self.assertFalse(app.exception)
        self.assertFalse(any("選択中の曲" in x.value for x in app.markdown))  # 「選択中の曲」の枠はない
        self.assertEqual(next(m for m in app.metric if m.label == "曲の数").value, "59")
        self.assertTrue(any("なぜ人気度を使わないのか" in x.value for x in app.subheader))
        self.assertEqual([m.label for m in app.metric][:3], ["音の特徴4つ", "音の特徴14項目", "ジャンル"])

    def test_search_button_opens_search_page(self):
        app = self.app().run()
        app.button(key="_home_step_search").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(any("曲の検索・選択" in x.value for x in app.title))

    def test_popularity_analysis_is_at_bottom_of_home(self):
        app = self.app().run()
        self.assertFalse(app.exception)
        self.assertIn("人気度との関係（詳しい分析）", [e.label for e in app.expander])
        self.assertTrue(any("① まとめて見たときの関係の強さ" in x.value for x in app.subheader))

    def test_selected_song_box_is_gone(self):
        app = self.app()
        app.session_state["selected_track_id"] = COMEDY
        app.run()
        self.assertFalse(app.exception)
        self.assertFalse(any("選択中の曲" in x.value for x in app.markdown))

    def test_similar_page_uses_shared_filters(self):
        app = self.app()
        app.session_state["selected_track_id"] = COMEDY
        app.run()
        app.switch_page("pages/似ている楽曲.py").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="_filter_method").value, "コサイン類似度")
        app.radio(key="_filter_method").set_value("ユークリッド距離").run()
        self.assertFalse(app.exception)
        app.slider(key="_filter_pop_max").set_value(0).run()
        self.assertFalse(app.exception)
        self.assertTrue(any("条件：人気度0以下" in (x.help or "") for x in app.caption))
        self.assertTrue(app.table[0].value["人気度"].astype(int).le(0).all())
        app.slider(key="_filter_pop_max").set_value(100).run()
        app.selectbox(key="_filter_region").set_value("japan").run()
        self.assertFalse(app.exception)
        # テスト用データには日本の曲がないので、条件に合う曲がないと案内される
        self.assertTrue(any("アーティストの条件" in x.value for x in app.warning))

    def test_grouping_page_uses_shared_data(self):
        app = self.app().run()
        app.switch_page("pages/グループ分け.py").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("該当: 59曲" in x.value for x in app.subheader))
        app.button(key="_group_search").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(any("曲の検索・選択" in x.value for x in app.title))


    def test_home_lists_every_genre_and_follows_search_history(self):
        app = self.app().run()
        self.assertFalse(app.exception)
        genres = [b for b in app.button if b.key and (b.key.startswith("cover") or b.key.startswith("genre_"))]
        self.assertEqual([b.label for b in genres], ["Rock", "Pop", "Jazz"])  # 主要ジャンルから順に、データにある全ジャンル
        self.assertTrue(any("人気の曲から探す" in x.value for x in app.html))
        app.session_state["search_history"] = [{"kind": "search", "text": "Hoshino", "time": "10:00"}]
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any("あなたへのおすすめ" in x.value for x in app.html))
        self.assertTrue(any("Hoshino" in x.value and "title=" in x.value for x in app.html))

    def test_similar_page_player_has_no_extra_open_button(self):
        app = self.app()
        app.session_state["selected_track_id"] = COMEDY
        app.run()
        app.switch_page("pages/似ている楽曲.py").run()
        self.assertFalse(app.exception)
        # プレイヤーを押せばSpotifyで開けるので、下の「Spotifyで曲を開く」ボタンは出さない
        self.assertFalse([b for b in app.get("link_button") if "Spotifyで曲を開く" in b.proto.label])
        self.assertTrue(app.get("iframe"))  # プレイヤーは出ている

if __name__ == "__main__":
    unittest.main()
