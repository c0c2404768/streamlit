"""及川担当：似ている楽曲の計算・表示、比較グラフ、試聴リンク。"""
import re
from urllib.parse import quote, quote_plus

import numpy as np
import pandas as pd
import streamlit as st
from music_app.tip import tip

from music_app.data import CORE_FEATURES, FEATURES as ALL_FEATURES, Catalog, LABELS
from music_app.filters import describe_filters, region_keep, render_filters, show_no_result
from music_app.selection import selected_track

FEATURES = CORE_FEATURES  # テンポ・力強さ・明るさ・ノリの良さ（班で共通の4特徴）
COLORS = ["#ffae69", "#52e6b2", "#80baff", "#d0a3ff"]
RADAR_FEATURES = ALL_FEATURES  # 比較グラフに出せる特徴（4特徴＋アコースティックらしさなど4つ）
FONT_LABEL, FONT_LEGEND = 16, 15  # 発表会で「グラフの文字が小さい」と指摘されたため大きくした
SIMILAR_POOL = 50      # 並べ替えの対象にする「似ている上位の曲」の数
HIDDEN_GEM_MAX = 30    # 隠れた名曲：人気度がこの値以下（全曲の下位約4割）
ORDERS = {"similar": "似ている順", "popular": "よく聴かれている曲から", "hidden": "隠れた名曲から"}
TABLE_CSS = """<style>
div[data-testid="stTable"] table { font-size: 1.05rem; }
div[data-testid="stTable"] th { font-size: 1.0rem; white-space: nowrap; }
</style>"""


@st.cache_data(show_spinner=False, max_entries=4)
def standardized_matrix(tracks: pd.DataFrame) -> np.ndarray:
    """4特徴を標準化（平均0・標準偏差1）した行列。行どうしの距離がユークリッド距離になる。"""
    values = tracks[list(FEATURES)].to_numpy(dtype=float)
    std = values.std(axis=0)
    return (values - values.mean(axis=0)) / np.where(std == 0, 1, std)


@st.cache_data(show_spinner=False, max_entries=4)
def similarity_matrix(tracks: pd.DataFrame) -> np.ndarray:
    """標準化 → L2正規化した行列。行どうしの内積がコサイン類似度になる。"""
    z = standardized_matrix(tracks)
    norm = np.linalg.norm(z, axis=1, keepdims=True)
    return z / np.where(norm == 0, 1, norm)


def find_similar(tracks: pd.DataFrame, matrix: np.ndarray, track_id: str, top_n=10,
                 max_popularity=None, other_genre=False, method="cos", region="all") -> pd.DataFrame:
    """選んだ曲に似ている順で top_n 曲を返す。
    method="cos"：matrix はL2正規化した行列で、コサイン類似度（similarity）が高い順。
    method="euc"：matrix は標準化した行列で、ユークリッド距離（distance）が小さい順。"""
    positions = np.flatnonzero(tracks.track_id.to_numpy() == track_id)
    if len(positions) == 0:
        raise ValueError("指定された楽曲IDがデータにありません。")
    base = tracks.iloc[positions[0]]
    result = tracks.copy()
    if method == "euc":
        result["distance"] = np.linalg.norm(matrix - matrix[positions[0]], axis=1)
    else:
        result["similarity"] = matrix @ matrix[positions[0]]
    # 同じ曲が別のIDで登録されている場合も除く（自分自身のコピーが1位に出ないように）
    same_song = result._title.eq(base._title) & result._artist.eq(base._artist)
    result = result.loc[~same_song]
    if max_popularity is not None:
        result = result.loc[result.popularity.le(max_popularity)]
    if region != "all":
        result = result.loc[region_keep(result, region)]
    if other_genre:
        own = set(str(base.genres).split(" / "))
        result = result.loc[[not (set(str(g).split(" / ")) & own) for g in result.genres]]
    key, closer_first = ("distance", True) if method == "euc" else ("similarity", False)
    result = (result.sort_values([key, "popularity"], ascending=[closer_first, False], kind="stable")
              .drop_duplicates(["_title", "_artist"]).head(top_n).copy())
    result.insert(0, "rank", range(1, len(result) + 1))
    result["url"] = result.track_id.map(spotify_url)
    return result


def closest_features(base, row, n=2) -> list[str]:
    """基準の曲と特に近い特徴（似ている理由）を返す。"""
    diffs = {f: abs(row[f] - base[f]) / (200 if f == "tempo" else 1) for f in FEATURES}
    return [LABELS[f] for f in sorted(diffs, key=diffs.get)[:n]]


def radar_features(tracks: pd.DataFrame, songs: list) -> list[str]:
    """比較グラフに出せる特徴。列がない特徴や、表示する曲のどれかで値が空（Tunebatの追加曲など）の特徴は除く。"""
    usable = []
    for f in RADAR_FEATURES:
        if f in tracks.columns and all(pd.notna(pd.to_numeric(song.get(f), errors="coerce")) for song in songs):
            usable.append(f)
    return usable


def _scale(tracks: pd.DataFrame, feature: str) -> float:
    """0〜1にそろえるための割る数。テンポは最大値、曲の長さは極端に長い曲に引っぱられないよう上位1%の値。"""
    values = pd.to_numeric(tracks[feature], errors="coerce")
    if feature == "tempo":
        top = values.max()
    elif feature == "duration_min":
        top = values.quantile(0.99)
    else:
        return 1.0
    return float(top) if pd.notna(top) and top > 0 else 1.0


def radar_points(tracks: pd.DataFrame, base, rows: pd.DataFrame, features=FEATURES) -> pd.DataFrame:
    """レーダーチャート用に、各曲の特徴を円周上のx, y座標に変換する（値は0〜1）。"""
    features = list(features)
    scales = {f: _scale(tracks, f) for f in features}
    angles = np.pi / 2 - 2 * np.pi * np.arange(len(features)) / len(features)
    points = []
    songs = [("選んだ曲", base)] + [(f"{r['rank']}位 {r.track_name}", r) for _, r in rows.iterrows()]
    for order, (name, song) in enumerate(songs):
        values = [min(max(float(song[f]) / scales[f], 0.0), 1.0) for f in features]
        for k in range(len(features) + 1):  # 最初の点に戻って図形を閉じる
            i = k % len(features)
            raw = float(song[features[i]])
            points.append({"曲": name, "順": order, "k": k, "特徴": LABELS[features[i]],
                           "値": round(values[i], 3), "元の値": round(raw, 3),
                           "x": values[i] * np.cos(angles[i]), "y": values[i] * np.sin(angles[i])})
    return pd.DataFrame(points)


def radar_spec(points: pd.DataFrame, names: list[str], features=FEATURES, text_color: str = "#F4F5F7") -> dict:
    features = list(features)
    angles = np.pi / 2 - 2 * np.pi * np.arange(len(features)) / len(features)
    grid = [{"x": r * np.cos(a), "y": r * np.sin(a), "r": r, "k": k}
            for r in (0.25, 0.5, 0.75, 1.0) for k, a in enumerate([*angles, angles[0]])]
    spokes = [{"x": v * np.cos(a), "y": v * np.sin(a), "s": i, "k": v}
              for i, a in enumerate(angles) for v in (0, 1)]
    labels = []
    for f, a in zip(features, angles):
        c = np.cos(a)
        # 左右の文字は外側に向けて寄せ、上下は中央ぞろえにして、文字が図の外にはみ出さないようにする
        align = "center" if abs(c) < 0.2 else ("left" if c > 0 else "right")
        labels.append({"x": 1.1 * c, "y": 1.1 * np.sin(a), "label": LABELS[f], "align": align})
    axis = {"axis": None, "scale": {"domain": [-1.6, 1.6], "nice": False}}
    xy = {"x": {"field": "x", "type": "quantitative", **axis},
          "y": {"field": "y", "type": "quantitative", **axis}}
    label_layer = lambda align: {
        "data": {"values": [l for l in labels if l["align"] == align]},
        "mark": {"type": "text", "fontSize": FONT_LABEL, "fontWeight": "bold", "align": align, "baseline": "middle",
                 "color": text_color},
        "encoding": {**xy, "text": {"field": "label"}}}
    records = points.to_dict("records")

    def song_layer(others: bool) -> dict:
        layer = {"data": {"values": records},
             "transform": [{"filter": "datum['順'] > 0" if others else "datum['順'] == 0"}],
             # 凡例の曲名をクリックすると、その曲だけを目立たせる（Shift+クリックで複数）
             "params": [{"name": "pick", "select": {"type": "point", "fields": ["曲"]}, "bind": "legend"}],
             "mark": {"type": "line", "point": {"size": 70, "filled": True}},
             "encoding": {**xy,
                          # 選んだ曲は太く、比べる曲は細くして、重なっても見分けやすくする
                          "strokeWidth": {"field": "順", "type": "ordinal", "legend": None,
                                          "scale": {"domain": [0, 1, 2, 3], "range": [4.5, 2.5, 2.5, 2.5]}},
                          "opacity": {"condition": {"param": "pick", "value": 1}, "value": 0.15},
                          "color": {"field": "曲", "type": "nominal", "sort": names,
                                    "scale": {"domain": names, "range": COLORS[:len(names)]},
                                    "legend": {"orient": "bottom", "columns": 1, "title": None,
                                               "labelLimit": 420, "labelFontSize": FONT_LEGEND,
                                               "labelColor": text_color, "symbolSize": 200,
                                               "symbolType": "stroke", "symbolStrokeWidth": 4}},
                          "order": {"field": "k"},
                          "tooltip": [{"field": "曲"}, {"field": "特徴"},
                                      {"field": "値", "title": "グラフ上の値（0〜1）"},
                                      {"field": "元の値", "title": "元の値"}]}}
        if not others:   # 凡例とクリック操作は1つ目の層にだけ付ける
            layer.pop("params")
            layer["encoding"]["color"] = {**layer["encoding"]["color"], "legend": None}
        return layer

    return {
        "height": 560,
        "padding": {"top": 10, "bottom": 10, "left": 10, "right": 10},
        "layer": [
            {"data": {"values": grid}, "mark": {"type": "line", "color": "#5c6270", "strokeWidth": 1},
             "encoding": {**xy, "detail": {"field": "r"}, "order": {"field": "k"}}},
            {"data": {"values": spokes}, "mark": {"type": "line", "color": "#444954", "strokeWidth": 1},
             "encoding": {**xy, "detail": {"field": "s"}, "order": {"field": "k"}}},
            *[label_layer(a) for a in ("center", "left", "right")],
            song_layer(others=True),
            song_layer(others=False),   # 選んだ曲は最後に描いて、ほかの線に隠れないようにする
        ],
    }


def spotify_url(track_id: str) -> str:
    return f"https://open.spotify.com/track/{track_id}"


def spotify_search_url(query: str) -> str:
    return "https://open.spotify.com/search/" + quote(query, safe="")


def show_player(track_id: str, query: str = ""):
    """Spotify の試聴プレーヤー。貼り付けで追加した曲で Spotify のIDがないときは、Spotify で曲名を探すリンクを出す。"""
    if re.fullmatch(r"[A-Za-z0-9]{22}", str(track_id)):
        st.iframe(spotify_embed_url(track_id), height=152)
    else:
        tip("この曲は貼り付けで追加した曲で、Spotify のIDがないため、ここでは試聴できません。")
        if query:
            st.link_button("Spotify で曲名を探して聴く", spotify_search_url(query), icon=":material/open_in_new:")


def spotify_embed_url(track_id: str) -> str:
    return f"https://open.spotify.com/embed/track/{track_id}"


def render_spotify_player(track_id, track_name, artists, height=152):
    """Spotify埋め込みプレイヤー。プレイヤーを押すとSpotifyで開けるので、別の「開く」ボタンは付けない。
    楽曲IDがなくて埋め込めないときだけ、Spotifyで曲名を探すボタンを出す。
    height：152 はジャケット小さめ、352 はジャケットを大きく表示する（Spotifyの埋め込みの標準の高さ）。"""
    track_id = "" if pd.isna(track_id) else str(track_id).strip()
    title = "" if pd.isna(track_name) else str(track_name).strip()
    artist = "" if pd.isna(artists) else str(artists).strip()
    is_spotify_id = len(track_id) == 22 and track_id.isascii() and track_id.isalnum()

    st.caption("試聴ソース：Spotify")
    if is_spotify_id:
        st.iframe(spotify_embed_url(track_id), height=height)
    else:
        st.info("Spotifyの楽曲IDがない、または無効なため、埋め込みプレイヤーを表示できません。")
        query = quote_plus(" ".join(value for value in (title, artist) if value))
        st.link_button("Spotifyで楽曲を検索", f"https://open.spotify.com/search/{query}")


def order_results(pool: pd.DataFrame, order: str, top_n: int) -> pd.DataFrame:
    """似ている上位の曲（pool）を、人気度を使って並べ替える。
    similar：似ている順のまま。popular：人気度が高い順（知っている曲から聴きたい人向け）。
    hidden：人気度が HIDDEN_GEM_MAX 以下の曲だけを似ている順に（まだ知らない曲を探したい人向け）。
    rank は似ている順の順位のまま残す。"""
    if order == "popular":
        pool = pool.sort_values("popularity", ascending=False, kind="stable")
    elif order == "hidden":
        pool = pool.loc[pd.to_numeric(pool.popularity, errors="coerce").le(HIDDEN_GEM_MAX)]
    return pool.head(top_n).copy()


def render_similar(catalog: Catalog):
    st.title("似ている楽曲")
    tip("選んだ曲と、テンポ・力強さ・明るさ・ノリの良さのバランスが近い曲を探します。")
    tracks = catalog.tracks
    song = selected_track(tracks)
    if song is None:
        st.info("まだ曲が選ばれていません。「曲の検索・選択」で基準にする曲を選んでください。")
        st.page_link("pages/曲の検索・選択.py", label="曲を検索して選ぶ", icon=":material/search:")
        st.stop()
    base = tracks.loc[tracks.track_id.eq(song["track_id"])].iloc[0]
    from music_app.artwork import artwork, tile, byline
    st.html(tile(base, artwork([base.track_id])))
    st.page_link("pages/曲の検索・選択.py", label="別の曲を選び直す", icon=":material/refresh:")

    # 絞り込み条件と表示の設定はサイドバーではなくページ内に置く（共通の filters を where 指定で使う）
    with st.expander("並べ方・表示数・絞り込み"):
        set_left, set_right = st.columns([1, 2])
        with set_left:
            st.subheader("表示の設定")
            top_n = st.slider("表示する曲数", 5, 20, 10, key="_similar_top_n")
            order = st.radio("並べ方（人気度の使い方）", list(ORDERS), format_func=ORDERS.get, key="_similar_order",
                             help=f"似ている上位{SIMILAR_POOL}曲の中で並べ替えます。"
                                  "「よく聴かれている曲から」は知っている曲から聴きたいとき、"
                                  f"「隠れた名曲から」は人気度{HIDDEN_GEM_MAX}以下のまだ知られていない曲を探したいときに使います。")
        with set_right:
            cond = render_filters(st.container())
    max_pop = cond["pop_max"] if cond["pop_max"] < 100 else None
    euclid = cond["method"] == "euc"
    matrix = standardized_matrix(tracks) if euclid else similarity_matrix(tracks)
    pool = find_similar(tracks, matrix, base.track_id, max(top_n, SIMILAR_POOL), max_pop, cond["other_genre"],
                        cond["method"], cond["region"])
    result = order_results(pool, order, top_n)
    if result.empty and not pool.empty:
        st.info(f"似ている上位{SIMILAR_POOL}曲の中に、人気度{HIDDEN_GEM_MAX}以下の曲はありませんでした。並べ方を変えてみてください。")
        st.stop()
    if result.empty:
        show_no_result()
        st.stop()
    result["reason"] = [" と ".join(closest_features(base, row)) + "が近い" for _, row in result.iterrows()]

    st.subheader("似ている曲のランキング")
    tip(describe_filters(cond), "いまの絞り込み条件")
    score = "distance" if euclid else "similarity"
    # スクロールや並べ替えができない固定の表にする（順位を左端の見出しにする）
    table = (result[["rank", "track_name", "artists", "genres", "popularity", score, "reason"]]
             .rename(columns={"rank": "順位", "track_name": "曲名", "artists": "アーティスト",
                              "genres": "ジャンル", "popularity": "人気度", "similarity": "類似度",
                              "distance": "距離", "reason": "似ている理由"})
             .set_index("順位"))
    table[table.columns[4]] = table[table.columns[4]].map("{:.3f}".format)
    table["人気度"] = table["人気度"].map(lambda v: "" if pd.isna(v) else f"{int(v)}")  # 23.0000 ではなく 23 と出す
    st.markdown(TABLE_CSS, unsafe_allow_html=True)
    images = artwork(result.track_id)
    st.html(byline())
    with st.container(key="ranking"):
        for _, row in result.iterrows():
            with st.container(key=f"rank_{int(row['rank'])}"):
                name, note, play = st.columns([4, 2.8, 1], vertical_alignment="center")
                name.html(f'<div class="rankrow"><span>{int(row["rank"]):02}</span>' + tile(row, images) + '</div>')
                note.caption(row["reason"])
                with play.popover("試聴", icon=":material/play_circle:", width="stretch"):
                    show_player(row["track_id"], f"{row['track_name']} {row['artists']}")
    with st.expander("順位・ジャンル・人気度とスコア"):
        st.table(table)
    base_pop = "不明" if pd.isna(base.popularity) else int(base.popularity)
    note = {"similar": "似ている順に並べています。",
            "popular": f"似ている上位{SIMILAR_POOL}曲を、人気度の高い順に並べています（順位は似ている順の順位）。",
            "hidden": f"似ている上位{SIMILAR_POOL}曲のうち、人気度{HIDDEN_GEM_MAX}以下の曲だけを似ている順に並べています。"}[order]
    tip(f"{note}人気度は0〜100で、大きいほどよく聴かれている曲です（選んだ曲は{base_pop}）。")
    st.page_link("pages/似ている曲の人気度.py", label="似ている曲と人気度をもっと詳しく比べる", icon=":material/compare_arrows:")


    left, right = st.columns([3, 2])
    with left:
        st.subheader("特徴の比較（上位3曲）")
        top3 = result.head(3)
        names = ["選んだ曲"] + [f"{r['rank']}位 {r.track_name}" for _, r in top3.iterrows()]
        usable = radar_features(tracks, [base] + [r for _, r in top3.iterrows()])
        # 曲が変わって出せる特徴が減ったとき、前に選んでいた特徴が残ってエラーにならないようにする
        kept = st.session_state.get("_similar_radar_features")
        if kept is not None:
            st.session_state["_similar_radar_features"] = [f for f in kept if f in usable] or usable
        chosen = st.multiselect("比べる特徴", usable, default=None if kept is not None else usable,
                                key="_similar_radar_features",
                                format_func=LABELS.get, help="3つ以上選ぶとグラフになります")
        if len(chosen) < 3:
            st.warning("比べる特徴を3つ以上選んでください。")
        else:
            # アプリはダークテーマなので文字は白系。ライトテーマに切り替えた人には黒系の文字にする
            theme = getattr(getattr(st.context, "theme", None), "type", None)
            text_color = "#1F2329" if theme == "light" else "#F4F5F7"
            st.vega_lite_chart(spec=radar_spec(radar_points(tracks, base, top3, chosen), names, chosen, text_color),
                               width="stretch")
            tip("太い線が選んだ曲です。下の曲名をクリックするとその曲だけが目立ちます（Shift+クリックで複数、空いている所をクリックで元に戻る）。")
        missing = [LABELS[f] for f in RADAR_FEATURES if f not in usable]
        if missing:
            tip(f"{'・'.join(missing)}は値がない曲があるため外しています。")
    with right:
        st.subheader("試聴")
        pick = st.selectbox("試聴する曲", result.track_id.tolist(), key="_similar_listen",
                            format_func=lambda i: f"{int(result.loc[result.track_id.eq(i), 'rank'].iloc[0])}位 "
                                                  f"{result.loc[result.track_id.eq(i), 'track_name'].iloc[0]}")
        picked_song = result.loc[result.track_id.eq(pick)].iloc[0]
        # 空いた場所を使い、試聴する曲はジャケットを大きく表示する（左のグラフとほぼ同じ高さになる）
        render_spotify_player(pick, picked_song.track_name, picked_song.artists, height=352)
        st.caption("選んだ曲")
        render_spotify_player(base.track_id, base.track_name, base.artists)
