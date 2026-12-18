import re
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps"))

import music_app.data as music_data
from music_app.data import (
    FEATURES, TUNEBAT_CSV, add_tunebat_tracks, dataset_source, load_catalog,
    prepare_catalog, read_csv_bytes, read_table_bytes,
)
from music_app.genre import comparison_takeaway, distribution_bins, genre_statistics, pairwise_statistics, summary_for_display
from music_app.search import UNREGISTERED, search_tracks, tracks_in_genre
from music_app.selection import select_track, selected_track
from music_app.tip import tip

COMEDY = "5SuOikwiRyPMVoIQDJUgSV"
GHOST = "4qPNDBW1i3p13qLCt0Ki3A"


def pick_track(app, track_id):
    """検索結果の表で行をクリックしたのと同じ状態にする（AppTest では表のクリックを再現できないため）。"""
    app.session_state["selected_track_id"] = track_id
    app.run()


def plotly_traces(app):
    return json.loads(app.get("plotly_chart")[0].proto.spec)["data"]


def fixture():
    def song(track_id, title, artist, genre, tempo, popularity=30, album="Album"):
        return dict(track_id=track_id, track_name=title, artists=artist, album_name=album,
                    track_genre=genre, popularity=popularity, tempo=tempo,
                    energy=.5, valence=.4, danceability=.6, acousticness=.2,
                    instrumentalness=.1, speechiness=.05, duration_ms=180000)
    rows = [song(COMEDY, "Comedy", "Gen Hoshino", "pop", 100, 73),
            song(COMEDY, "Comedy", "Gen Hoshino", "rock", 100, 73),
            song(GHOST, "Ghost - Acoustic", "Ben Woodward", "pop", 120, 55),
            song("same-name", "Comedy", "Gen Hoshino", "pop", 140, album="Other album"),
            song("full-width", "Ｈｅｌｌｏ", "ＡＢＣ", "rock", 160)]
    rows += [song(f"extra-{i:03d}", f"Extra {i:03d}", "Artist", "jazz", 100+i, i % 100) for i in range(55)]
    return pd.DataFrame(rows)


class DataAndSearchTests(unittest.TestCase):
    def setUp(self):
        self.catalog = prepare_catalog(fixture())

    def test_tip_formats_list_as_markdown_bullets(self):
        with patch("music_app.tip.st.caption") as caption:
            tip(["first note", "second note"])
        caption.assert_called_once_with(
            "補足",
            help="- first note\n- second note",
        )

    def test_memberships_and_optional_features(self):
        self.assertEqual(len(self.catalog.tracks), 59)
        self.assertEqual(len(self.catalog.genre_rows), 60)
        self.assertEqual(self.catalog.features, FEATURES)
        track = self.catalog.tracks.set_index("track_id").loc[COMEDY]
        self.assertEqual(track.genres, "pop / rock")
        self.assertEqual(track.duration_min, 3)
        duplicate = pd.concat([fixture(), fixture().head(1)], ignore_index=True)
        self.assertEqual(len(prepare_catalog(duplicate).genre_rows), 60)

    def test_numeric_validation_and_missing_columns(self):
        raw = fixture()
        raw.loc[0, "tempo"] = 0
        raw["energy"] = raw.energy.astype(object)
        raw.loc[1, "energy"] = "bad"
        cleaned = prepare_catalog(raw)
        self.assertFalse(cleaned.tracks.track_id.eq(COMEDY).any())
        with self.assertRaisesRegex(ValueError, "track_id"):
            prepare_catalog(pd.DataFrame({"tempo": [100]}))
        minimal = fixture().drop(columns=["acousticness", "instrumentalness", "speechiness", "duration_ms"])
        self.assertEqual(len(prepare_catalog(minimal).features), 4)

    def test_utf8_and_cp932(self):
        raw = fixture().head(1).copy()
        raw["track_name"] = "日本語の曲"
        for encoding in ("utf-8-sig", "cp932"):
            result = read_csv_bytes(raw.to_csv(index=False).encode(encoding))
            self.assertEqual(result.iloc[0].track_name, "日本語の曲")

    def test_parquet_bytes_round_trip(self):
        raw = fixture().head(1).copy()
        raw["track_name"] = "日本語の曲"
        result = read_table_bytes(raw.to_parquet(index=False), "songs.parquet")
        self.assertEqual(result.iloc[0].track_name, "日本語の曲")

    def test_load_catalog_from_parquet(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "tracks.parquet"
            fixture().to_parquet(path, index=False)
            catalog = load_catalog(str(path), path.stat().st_mtime_ns)
        self.assertEqual(len(catalog.tracks), 59)
        self.assertEqual(catalog.tracks.iloc[0].track_name, "Comedy")

    def test_normalized_multiword_search_and_literal_symbols(self):
        tracks = self.catalog.tracks
        self.assertEqual(search_tracks(tracks, "  ＣＯＭＥＤＹ　gen   ").track_id.tolist(), [COMEDY, "same-name"])
        self.assertEqual(search_tracks(tracks, "hello abc").track_id.tolist(), ["full-width"])
        self.assertTrue(search_tracks(tracks, "[").empty)
        self.assertTrue(search_tracks(tracks, "missing_song").empty)
        self.assertEqual(search_tracks(tracks, "Comedy", "人気度順").iloc[0].track_id, COMEDY)
        self.assertEqual(search_tracks(tracks, "星野源 Comedy").iloc[0].track_id, COMEDY)

    def test_additional_tracks_preserve_missing_values_and_original_genres(self):
        extra = fixture().iloc[:2].copy()
        extra.loc[extra.index[0], ["track_name", "artists", "tempo"]] = ["喜劇", "星野源", 190]
        extra.loc[extra.index[1], ["track_id", "track_name", "artists"]] = ["new-track", "元気を出して", "Mariya Takeuchi"]
        extra["track_genre"] = pd.NA
        extra["acousticness"] = float("nan")
        catalog = add_tunebat_tracks(self.catalog, extra)
        self.assertEqual(len(catalog.tracks), 60)
        pd.testing.assert_frame_equal(catalog.genre_rows, self.catalog.genre_rows)
        lookup = catalog.tracks.set_index("track_id")
        self.assertEqual(lookup.loc[COMEDY, "tempo"], 100)
        self.assertEqual(lookup.loc[COMEDY, "genres"], "pop / rock")
        self.assertEqual(lookup.loc[COMEDY, "data_sources"], "CSV / Tunebat")
        self.assertEqual(search_tracks(catalog.tracks, "Comedy Gen").iloc[0].track_id, COMEDY)
        self.assertEqual(search_tracks(catalog.tracks, "喜劇 星野源").iloc[0].track_id, COMEDY)
        self.assertEqual(search_tracks(catalog.tracks, "竹内まりや").iloc[0].track_id, "new-track")
        self.assertEqual(tracks_in_genre(catalog, UNREGISTERED).track_id.tolist(), ["new-track"])
        self.assertEqual(set(tracks_in_genre(catalog, "rock").track_id), {COMEDY, "full-width"})
        state = {}
        song = select_track(catalog.tracks, "new-track", state)
        self.assertEqual(song["genres"], "未登録")
        self.assertIsNone(song["acousticness"])

    def test_bundled_ten_thousand_tracks_have_correct_units_and_coverage(self):
        extra = read_csv_bytes(TUNEBAT_CSV.read_bytes())
        self.assertEqual(len(extra), 10000)
        self.assertEqual(extra.track_id.nunique(), 10000)
        self.assertTrue(extra.track_genre.isna().all())
        first = extra.set_index("track_id").loc["3igzzZE41AOz8aHFMGRsqi"]
        self.assertEqual(first.track_name, "元気を出して")
        self.assertEqual(first.energy, .6)
        self.assertEqual(first.tempo, 183)
        for feature in ("energy", "valence", "danceability"):
            self.assertTrue(extra[feature].between(0, 1).all())
        for feature in ("duration_ms", "acousticness", "instrumentalness", "speechiness"):
            self.assertEqual(extra[feature].notna().sum(), 155)
        catalog = prepare_catalog(extra)
        self.assertEqual(len(catalog.tracks), 10000)
        self.assertTrue(catalog.genre_rows.empty)

    def test_same_titles_and_selection_validation(self):
        results = search_tracks(self.catalog.tracks, "Comedy")
        self.assertEqual(len(results), 2)
        state = {}
        select_track(self.catalog.tracks, COMEDY, state)
        self.assertEqual(state["selected_track_id"], COMEDY)
        self.assertNotIn("_search", state["selected_track"])
        self.assertEqual(selected_track(self.catalog.tracks, state)["genres"], "pop / rock")
        self.assertIsNone(selected_track(self.catalog.tracks.iloc[0:0], state))
        self.assertNotIn("selected_track_id", state)

    def test_quartiles_and_pairs(self):
        rows = self.catalog.genre_rows[self.catalog.genre_rows.track_genre.eq("pop")].copy()
        rows.loc[:, "tempo"] = [100, 120, 140]
        summary = genre_statistics(rows, ("tempo",))
        row = summary.iloc[0]
        self.assertEqual((row["median"], row.q1, row.q3, row.iqr), (120, 110, 130, 20))
        full = genre_statistics(self.catalog.genre_rows, self.catalog.features)
        pairs = pairwise_statistics(full, ["pop", "rock", "jazz"])
        self.assertEqual(len(pairs), 24)
        self.assertTrue((pairs["中央値の差"] >= 0).all())
        display = summary_for_display(summary)
        self.assertEqual(display.columns[:3].tolist(), ["特徴量", "ジャンル", "曲数"])
        self.assertEqual(display.iloc[0]["特徴量"], "テンポ（BPM）")

    def test_tempo_takeaway_groups_nearly_equal_genres(self):
        typical = pd.Series({"j-pop": 123.85, "rock": 123.87, "jazz": 109.19})
        self.assertIn("**j-pop・rock** はほぼ同じ速さ", comparison_takeaway(typical, "tempo"))
        self.assertIn("**jazz** は「ゆっくり」寄り", comparison_takeaway(typical, "tempo"))
        self.assertEqual(comparison_takeaway(typical.drop("jazz"), "tempo"),
                         "比べたジャンル同士は、ほぼ同じ速さです。")

    def test_distribution_counts_include_maximum_and_use_each_genre_as_denominator(self):
        rows = pd.DataFrame({"track_genre": ["pop", "pop", "rock"], "energy": [0, 1, 1]})
        points, domain = distribution_bins(rows, "energy", None)
        self.assertLess(domain[0], 0)
        self.assertGreater(domain[1], 1)
        self.assertEqual(points.groupby("genre")["count"].sum().to_dict(), {"pop": 2, "rock": 1})
        self.assertEqual(points.groupby("genre").share.sum().to_dict(), {"pop": 1.0, "rock": 1.0})
        self.assertEqual(points.query("genre == 'rock' and share == 1").shape[0], 1)
        self.assertEqual(points.query("genre == 'rock' and share == 1").iloc[0]["mid"], 1)

    def test_duration_chart_keeps_a_selected_song_outside_the_genre_range(self):
        rows = pd.DataFrame({"track_genre": ["pop", "rock"], "duration_min": [2.7, 3.3]})
        points, domain = distribution_bins(rows, "duration_min", 5.8)
        self.assertLess(domain[0], 2.7)
        self.assertGreater(domain[1], 5.8)
        self.assertEqual(points.loc[points["count"].gt(0), "mid"].tolist(), [2.5, 3.5])

    def test_missing_explicit_path_does_not_fall_back(self):
        with patch.dict(os.environ, {"SPOTIFY_DATASET_PATH": str(ROOT / "not_present.csv")}):
            with self.assertRaises(FileNotFoundError):
                dataset_source()

    def test_dataset_source_prefers_parquet_over_csv(self):
        with tempfile.TemporaryDirectory() as temporary:
            data_dir = Path(temporary) / "data"
            data_dir.mkdir()
            parquet_path = data_dir / "dataset.parquet"
            csv_path = data_dir / "dataset.csv"
            parquet_path.touch()
            csv_path.touch()
            with patch.object(music_data, "REPOSITORY_ROOT", Path(temporary)), patch.dict(os.environ, {"SPOTIFY_DATASET_PATH": ""}):
                self.assertEqual(Path(dataset_source()[0]), parquet_path)
                parquet_path.unlink()
                self.assertEqual(Path(dataset_source()[0]), csv_path)


class PageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name) / "tracks.csv"
        fixture().to_csv(self.path, index=False)
        self.environment = patch.dict(os.environ, {"SPOTIFY_DATASET_PATH": str(self.path)})
        self.environment.start()

    def tearDown(self):
        self.environment.stop()
        self.temporary.cleanup()

    def app(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file(str(ROOT / "apps/main.py"), default_timeout=60).run()
        app.switch_page("pages/曲の検索・選択.py").run()
        self.assertFalse(app.exception)
        return app

    def test_search_pagination_selection_and_page_handoff(self):
        app = self.app()
        self.assertEqual(app.number_input(key="_search_page").max, 6)  # 1ページ10曲
        self.assertTrue(app.button(key="_search_prev").disabled)
        app.button(key="_search_next").click().run()
        self.assertEqual(app.number_input(key="_search_page").value, 2)
        app.button(key="_search_prev").click().run()
        self.assertEqual(app.number_input(key="_search_page").value, 1)
        app.number_input(key="_search_page").set_value(2).run()
        self.assertFalse(app.exception)
        self.assertLessEqual(len([b for b in app.button if b.key and b.key.startswith("_pick_")]), 10)
        app.text_input(key="_search_query").set_value("comedy gen").run()
        self.assertEqual(app.number_input(key="_search_page").value, 1)
        pick_track(app, COMEDY)
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["selected_track_id"], COMEDY)
        app.text_input(key="_search_query").set_value("missing_song").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("該当する曲がありません" in x.value for x in app.warning))
        self.assertEqual(app.session_state["selected_track_id"], COMEDY)
        app.switch_page("pages/ジャンル比較.py").run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.selectbox(key="_genre_feature").options), 8)
        self.assertFalse(any("大きな点がある場所ほど" in x.value for x in app.caption))
        self.assertTrue(any("基準曲：Comedy" in x.value for x in app.caption))
        app.button(key="_genre_use_selected").click().run()
        self.assertEqual(app.multiselect(key="genre_choices").value, ["pop", "rock"])
        app.multiselect(key="genre_choices").set_value([]).run()
        self.assertFalse(app.exception)
        self.assertTrue(any("1つ以上" in x.value for x in app.info))
        app.multiselect(key="genre_choices").set_value(["pop", "rock"]).run()
        app.selectbox(key="_genre_explore").set_value("rock").run()
        app.button(key="_genre_open_tracks").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="_search_genre").value, "rock")
        self.assertEqual(app.text_input(key="_search_query").value, "")
        self.assertEqual(len([b for b in app.button if str(b.key).startswith("_pick_")]), 2)  # 検索結果の行（選ぶボタン）
        # AppTestの次回実行先も、switch_pageで描画されたページに合わせる。
        app.switch_page("pages/曲の検索・選択.py").run()
        self.assertEqual(app.session_state["selected_track_id"], COMEDY)
        app.button(key="_search_clear").click().run()
        self.assertFalse(app.exception)
        self.assertNotIn("selected_track_id", app.session_state)

    def test_search_rows_pick_and_lock(self):
        app = self.app()
        app.text_input(key="_search_query").set_value("comedy gen").run()
        app.button(key=f"_pick_{COMEDY}").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["selected_track_id"], COMEDY)
        self.assertTrue(any("を選びました" in x.value for x in app.markdown))  # 選んだあとの案内が上に出る
        others = [b for b in app.button if str(b.key).startswith("_pick_") and b.key != f"_pick_{COMEDY}"]
        self.assertTrue(all(b.disabled for b in others))  # 選んだあとはほかの曲を選べない
        app.button(key="_search_reselect").click().run()
        self.assertNotIn("selected_track_id", app.session_state)
        self.assertFalse(app.button(key=f"_pick_{COMEDY}").disabled)
        app.button(key=f"_pick_{COMEDY}").click().run()
        app.button(key=f"_pick_{COMEDY}").click().run()  # 「選択中」をもう一度押すと解除
        self.assertFalse(app.exception)
        self.assertNotIn("selected_track_id", app.session_state)

    def test_search_region_filter(self):
        app = self.app()

        def count():
            text = next(x.value for x in app.markdown if x.value.startswith("検索結果"))
            return int(re.search(r"\*\*([\d,]+)曲\*\*", text).group(1).replace(",", ""))

        everyone = count()
        app.selectbox(key="_search_region").set_value("japan").run()
        self.assertFalse(app.exception)
        japan = count() if any(x.value.startswith("検索結果") for x in app.markdown) else 0
        app.selectbox(key="_search_region").set_value("overseas").run()
        self.assertFalse(app.exception)
        overseas = count() if any(x.value.startswith("検索結果") for x in app.markdown) else 0
        self.assertEqual(japan + overseas, everyone)

    def test_group_page_filters_songs_without_keyword_search(self):
        raw = fixture()
        extras = []
        for i in range(550):
            row = raw.iloc[0].copy()
            row["track_id"] = f"group-{i:03d}"
            row["track_name"] = f"Group track {i:03d}"
            extras.append(row)
        pd.concat([raw, pd.DataFrame(extras)], ignore_index=True).to_csv(self.path, index=False)

        app = self.app()
        app.text_input(key="_search_query").set_value("Comedy").run()
        pick_track(app, COMEDY)
        app.switch_page("pages/グループ分け.py").run()

        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["selected_track_id"], COMEDY)
        self.assertTrue(any("選択中の曲: Comedy / 星野源" in item.value for item in app.info))  # アーティスト名は日本語で表示
        self.assertFalse(any(item.key == "_group_keyword" for item in app.text_input))
        similarities = app.dataframe[0].value
        self.assertEqual(len(similarities), 100)
        self.assertNotIn("Comedy", similarities["曲名"].tolist())
        self.assertIn("特徴距離", similarities.columns)
        self.assertEqual(similarities["特徴距離"].tolist(), sorted(similarities["特徴距離"].tolist()))
        selected_mood_caption = next(item.value.split(":", 1)[1].strip()
                                     for item in app.caption if item.value.startswith("ムード:"))
        self.assertEqual(app.selectbox(key="_group_mood_filter_all").value, "すべて表示")
        self.assertTrue(any(f"ムード: {selected_mood_caption}" in item.value for item in app.caption))
        mood_options = app.selectbox(key="_group_mood_filter_all").options[1:]
        mood_traces = [
            trace for trace in plotly_traces(app)
            if trace.get("name") in mood_options
        ]
        self.assertEqual({trace["name"] for trace in mood_traces}, set(mood_options))
        self.assertTrue(all(len(trace.get("customdata", [])) <= 25 for trace in mood_traces))
        self.assertLessEqual(sum(len(trace.get("customdata", [])) for trace in mood_traces), 75)
        self.assertTrue(any(trace.get("name") == "選択中の曲" for trace in plotly_traces(app)))
        other_mood = next(
            mood for mood in app.selectbox(key="_group_mood_filter_all").options
            if mood not in ("すべて表示", selected_mood_caption)
        )
        app.selectbox(key="_group_mood_filter_all").set_value(other_mood).run()
        other_mood_results = app.dataframe[0].value
        self.assertTrue(other_mood_results["ムード（グループ）"].eq(other_mood).all())
        self.assertTrue(any(f"該当: {len(other_mood_results)}曲" in item.value for item in app.subheader))
        self.assertTrue(all(
            trace.get("name") == other_mood
            for trace in plotly_traces(app)
            if trace.get("name") != "選択中の曲"
        ))

        app.selectbox(key="_group_mood_filter_all").set_value(selected_mood_caption).run()
        self.assertEqual(len(app.dataframe[0].value), 100)
        app.selectbox(key="_group_mood_filter_all").set_value("すべて表示").run()
        self.assertEqual(len(app.dataframe[0].value), 100)
        app.slider[0].set_value((101, 101)).run()
        bpm_results = app.dataframe[0].value
        self.assertEqual(bpm_results["BPM"].tolist(), [101])
        self.assertTrue(any("該当: 1曲" in item.value for item in app.subheader))
        bpm_chart_rows = [
            row
            for trace in plotly_traces(app)
            if trace.get("name") != "選択中の曲"
            for row in trace.get("customdata", [])
        ]
        self.assertTrue(bpm_chart_rows)
        self.assertTrue(all(row[2] == 101 for row in bpm_chart_rows))

        app.switch_page("pages/曲の検索・選択.py").run()
        app.text_input(key="_search_query").set_value("Ghost").run()
        pick_track(app, GHOST)
        app.switch_page("pages/グループ分け.py").run()
        selected_mood_caption = next(item.value.split(":", 1)[1].strip()
                                     for item in app.caption if item.value.startswith("ムード:"))
        self.assertEqual(app.session_state["selected_track_id"], GHOST)
        self.assertTrue(any("選択中の曲: Ghost - Acoustic / Ben Woodward" in item.value for item in app.info))
        self.assertFalse(any(item.key == "_group_keyword" for item in app.text_input))
        selected_mood_caption = next(item.value.split(":", 1)[1].strip()
                                     for item in app.caption if item.value.startswith("ムード:"))
        self.assertEqual(app.selectbox(key="_group_mood_filter_all").value, "すべて表示")
        self.assertTrue(any(f"ムード: {selected_mood_caption}" in item.value for item in app.caption))
        self.assertIn("特徴距離", app.dataframe[0].value.columns)
        app.button(key="_group_clear_selected_song").click().run()
        self.assertNotIn("selected_track_id", app.session_state)
        self.assertFalse(any("選択中の曲:" in item.value for item in app.info))
        self.assertFalse(any(item.key == "_group_keyword" for item in app.text_input))
        self.assertEqual(app.selectbox(key="_group_mood_filter_all").value, "すべて表示")
        mood_traces = [
            trace for trace in plotly_traces(app)
            if trace.get("name") in app.selectbox(key="_group_mood_filter_all").options[1:]
        ]
        self.assertTrue(all(len(trace.get("customdata", [])) <= 25 for trace in mood_traces))
        self.assertLessEqual(sum(len(trace.get("customdata", [])) for trace in mood_traces), 75)
        self.assertFalse(any(trace.get("name") == "選択中の曲" for trace in plotly_traces(app)))

    def test_group_map_hover_details_and_point_limit(self):
        app = self.app()
        app.session_state["selected_track_id"] = COMEDY
        app.switch_page("pages/グループ分け.py").run()

        self.assertFalse(app.exception)
        chart = app.get("plotly_chart")[0]
        figure = json.loads(chart.proto.spec)
        counts = {}
        selected_points = []
        for trace in figure["data"]:
            for point in trace.get("customdata", []):
                counts[point[3]] = counts.get(point[3], 0) + 1
                if point[8].startswith("★"):
                    selected_points.append(point)

        self.assertTrue(counts)
        self.assertLessEqual(max(counts.values()), 25)
        self.assertLessEqual(sum(counts.values()), 75)
        self.assertEqual(len(selected_points), 1)
        self.assertEqual(selected_points[0][0], COMEDY)
        expected_colors = {
            "ポップ・ハッピー系（明るい・気分が上がる）": "#FACC15",
            "バラード・チル系（静か・落ち着き）": "#38BDF8",
            "ロック・エナジー系（激しい・スピード感）": "#FB7185",
        }
        mood_traces = [trace for trace in figure["data"] if trace["name"] != "選択中の曲"]
        self.assertTrue(mood_traces)
        for trace in figure["data"]:
            if trace["name"] == "選択中の曲":
                marker = trace["marker"]
                self.assertEqual(marker["color"], "#FFFFFF")
                self.assertEqual(marker["line"]["color"], "#111827")
                self.assertGreater(marker["size"], 9)
                continue
            marker = trace["marker"]
            self.assertEqual(marker["color"], expected_colors[trace["name"]])
            self.assertEqual(marker["opacity"], 0.82)
            self.assertEqual(marker["line"]["color"], "rgba(255,255,255,0.35)")
            self.assertEqual(marker["line"]["width"], 1)
        self.assertEqual(figure["layout"]["paper_bgcolor"], "#2B2D33")
        self.assertEqual(figure["layout"]["plot_bgcolor"], "#2B2D33")
        self.assertIn("gridcolor", figure["layout"]["xaxis"])
        hovertemplate = next(trace["hovertemplate"] for trace in figure["data"])
        for detail in ("ムードグループ", "Valence", "Energy", "BPM", "Danceability", ".3f", ".1f"):
            self.assertIn(detail, hovertemplate)
        self.assertTrue(any("試聴ソース：Spotify" in item.value for item in app.caption))

        app.session_state["selected_track_id"] = "full-width"
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any("楽曲IDがない、または無効" in item.value for item in app.info))

    def test_group_map_selection_moves_and_clears_on_deselect(self):
        app = self.app()
        app.session_state["selected_track_id"] = COMEDY
        app.switch_page("pages/グループ分け.py").run()
        self.assertFalse(app.exception)

        chart = app.get("plotly_chart")[0]
        regular_traces = [
            trace for trace in json.loads(chart.proto.spec)["data"]
            if trace["name"] != "選択中の曲"
        ]
        track_ids = [
            point[0]
            for trace in regular_traces
            for point in trace["customdata"]
        ]
        first_track_id, second_track_id = track_ids[:2]

        def set_point_selection(track_id):
            app.session_state[chart.key] = {
                "selection": {
                    "points": [{"id": track_id, "customdata": [track_id]}],
                    "point_indices": [0],
                    "box": [],
                    "lasso": [],
                }
            }

        set_point_selection(first_track_id)
        app.run()
        self.assertEqual(app.session_state["_group_play_track_id"], first_track_id)
        table = app.get("dataframe")[0]
        self.assertTrue(app.session_state[table.key]["selection"]["rows"])

        app.run()
        self.assertEqual(app.session_state["_group_play_track_id"], first_track_id)

        set_point_selection(second_track_id)
        app.run()
        self.assertEqual(app.session_state["_group_play_track_id"], second_track_id)

        app.session_state[chart.key] = {
            "selection": {"points": [], "point_indices": [], "box": [], "lasso": []}
        }
        app.run()
        self.assertIsNone(app.session_state["_group_play_track_id"])
        self.assertTrue(any("点をクリックすると" in item.value for item in app.info))

    def test_group_result_selection_highlights_and_plays_on_map(self):
        app = self.app()
        app.session_state["selected_track_id"] = COMEDY
        app.switch_page("pages/グループ分け.py").run()
        self.assertFalse(app.exception)

        app.session_state["_group_table_selected_track_id"] = GHOST
        app.session_state["_group_table_selection_source"] = "table"
        app.session_state["_group_table_selection_revision"] = 1
        app.run()

        traces = plotly_traces(app)
        selected_trace = next(trace for trace in traces if trace.get("ids") == [GHOST])
        self.assertEqual(selected_trace["name"], "一覧から選択中の曲")
        self.assertEqual(selected_trace["marker"]["symbol"], "diamond")
        self.assertEqual(app.session_state["_group_play_track_id"], GHOST)
        self.assertLessEqual(
            sum(len(trace.get("ids", [])) for trace in traces),
            75,
        )

    def test_group_map_selection_adds_song_outside_top_results_to_table(self):
        raw = fixture()
        extras = []
        for i in range(250):
            row = raw.iloc[5 + (i % (len(raw) - 5))].to_dict()
            row.update(
                track_id=f"large-{i:03d}",
                track_name=f"Large {i:03d}",
                artists=f"Artist {i % 7}",
                tempo=60 + i % 160,
                energy=0.1 + (i % 5) * 0.17,
                valence=0.1 + (i % 4) * 0.23,
                danceability=0.1 + (i % 6) * 0.14,
            )
            extras.append(row)
        pd.concat([raw, pd.DataFrame(extras)], ignore_index=True).to_csv(
            self.path,
            index=False,
        )

        app = self.app()
        app.switch_page("pages/グループ分け.py").run()
        self.assertFalse(app.exception)

        chart = app.get("plotly_chart")[0]
        table = app.get("dataframe")[0]
        visible_names = set(table.value.iloc[:, 0].astype(str))
        target = next(
            point
            for trace in plotly_traces(app)
            if trace.get("customdata")
            for point in trace["customdata"]
            if str(point[1]) not in visible_names
        )
        app.session_state[chart.key] = {
            "selection": {
                "points": [{"id": target[0], "customdata": target}],
                "point_indices": [0],
                "box": [],
                "lasso": [],
            }
        }
        app.run()

        selected_table = app.get("dataframe")[0]
        self.assertEqual(app.session_state["_group_table_selected_track_id"], target[0])
        self.assertEqual(
            app.session_state[selected_table.key]["selection"]["rows"],
            [100],
        )
        self.assertIn(str(target[1]), set(selected_table.value.iloc[:, 0].astype(str)))

    def test_unknown_genre_song_can_be_compared_without_invented_values(self):
        raw = fixture()
        extra = raw.iloc[:1].copy()
        extra["track_id"] = "new-track"
        extra["track_name"] = "元気を出して"
        extra["artists"] = "Mariya Takeuchi"
        extra["track_genre"] = pd.NA
        extra["data_sources"] = "Tunebat"
        extra["duration_ms"] = float("nan")
        pd.concat([raw, extra], ignore_index=True).to_csv(self.path, index=False)
        app = self.app()
        app.run()
        app.text_input(key="_search_query").set_value("竹内まりや").run()
        self.assertEqual(len([b for b in app.button if str(b.key).startswith("_pick_")]), 1)
        pick_track(app, "new-track")
        app.switch_page("pages/ジャンル比較.py").run()
        self.assertFalse(app.exception)
        self.assertFalse(any(x.key == "_genre_use_selected" for x in app.button))
        self.assertTrue(any("ジャンルは未登録" in (x.help or "") for x in app.caption))
        self.assertFalse(any("オレンジの破線" in x.value for x in app.caption))
        app.selectbox(key="_genre_feature").set_value("energy").run()
        self.assertFalse(app.exception)
        self.assertFalse(any("大きな点がある場所ほど" in x.value for x in app.caption))
        app.selectbox(key="_genre_feature").set_value("duration_min").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("この特徴の値が収録されていません" in (x.help or "") for x in app.caption))
        app.button(key="_genre_open_tracks").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["selected_track_id"], "new-track")

    def test_unselected_and_bad_csv_are_explained(self):
        app = self.app()
        self.assertTrue(any("検索結果から" in x.value for x in app.info))
        self.path.write_text("wrong_column\n1\n", encoding="utf-8")
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any("読み込めません" in x.value for x in app.error))


if __name__ == "__main__":
    unittest.main()
