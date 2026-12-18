"""検索履歴（小林担当）のテスト。"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps"))
sys.path.insert(0, str(ROOT / "tests"))

from music_app.history import KEY, LIMIT, clear, picks, record_pick, record_search, searches
from test_music_app import COMEDY


class HistoryTests(unittest.TestCase):
    def test_search_words_newest_first_without_duplicates(self):
        state = {}
        for word in ["星野源", "comedy", "  ", "星野源"]:
            record_search(word, state)
        self.assertEqual([r["text"] for r in searches(state)], ["星野源", "comedy"])  # 空白は残さず、同じ言葉は新しい位置へ

    def test_picked_songs_and_limit_and_clear(self):
        state = {}
        record_pick("a", "A", "x", state)
        record_pick("b", "B", "y", state)
        record_pick("a", "A", "x", state)
        self.assertEqual([r["track_id"] for r in picks(state)], ["a", "b"])
        for i in range(LIMIT + 10):
            record_search(f"word{i}", state)
        self.assertLessEqual(len(state[KEY]), LIMIT)
        clear(state)
        self.assertEqual(state[KEY], [])


class HistoryPageTests(unittest.TestCase):
    def app(self):
        from streamlit.testing.v1 import AppTest
        return AppTest.from_file(str(ROOT / "apps/main.py"), default_timeout=60)

    def test_empty_history_page(self):
        app = self.app().run()
        app.switch_page("pages/検索履歴.py").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("まだ履歴がありません" in x.value for x in app.info))

    def test_search_and_pick_appear_in_history(self):
        app = self.app().run()
        app.switch_page("pages/曲の検索・選択.py").run()
        app.text_input(key="_search_query").set_value("comedy gen").run()
        app.button(key=f"_pick_{COMEDY}").click().run()
        app.switch_page("pages/検索履歴.py").run()
        self.assertFalse(app.exception)
        text = " ".join(x.value for x in app.markdown)
        self.assertIn("comedy gen", text)
        self.assertIn("Comedy", text)
        app.button(key="_history_search_0").click().run()  # もう一度検索 → 検索ページへ
        self.assertFalse(app.exception)
        self.assertEqual(app.text_input(key="_search_query").value, "comedy gen")
        app.switch_page("pages/検索履歴.py").run()
        app.button(key="_history_clear").click().run()
        self.assertTrue(any("まだ履歴がありません" in x.value for x in app.info))

    def test_history_pages_by_ten(self):
        app = self.app()
        app.session_state["search_history"] = [{"kind": "search", "text": f"word{i}", "time": "10:00"} for i in range(25)]
        app.run()
        app.switch_page("pages/検索履歴.py").run()
        self.assertFalse(app.exception)
        keys = lambda: {b.key for b in app.button if str(b.key).startswith("_history_search_")}
        self.assertEqual(len(keys()), 10)
        self.assertNotIn("_history_search_10", keys())
        app.button(key="_history_next").click().run()
        self.assertFalse(app.exception)
        self.assertIn("_history_search_10", keys())
        self.assertNotIn("_history_search_0", keys())
        self.assertTrue(app.button(key="_history_prev").disabled is False)

    def test_compare_page_has_spotify_listening(self):
        app = self.app()
        app.session_state["selected_track_id"] = COMEDY
        app.run()
        app.switch_page("pages/似ている曲の人気度.py").run()
        self.assertFalse(app.exception)
        self.assertFalse(any(x.key == "_compare_listen" for x in app.selectbox))  # 下の試聴欄はない
        listen = [b for b in app.button if str(b.key).startswith("_listen_")]
        self.assertGreaterEqual(len(listen), 4)  # 3曲と、選んだ曲に「聴く」
        listen[0].click().run()  # 押すと、画面の中央にプレーヤーが開く
        self.assertFalse(app.exception)


if __name__ == "__main__":
    unittest.main()
