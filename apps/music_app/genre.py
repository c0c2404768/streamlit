"""入江担当：音の特徴からジャンルを見比べ、曲を探す画面。"""
from itertools import combinations
from math import ceil, floor

import numpy as np
import pandas as pd
import streamlit as st

from music_app.data import ADDED_GENRE_SOURCES, Catalog, LABELS, UNITS
from music_app.selection import selected_track

DEFAULT_GENRES = ("j-pop", "rock", "jazz")
GENRE_COLORS = {"j-pop": "#52e6b2", "rock": "#72b3ff", "jazz": "#d6aeff"}
OTHER_COLORS = ("#746294", "#197887", "#945769", "#50678A", "#598241", "#875686",
                "#286654", "#576175", "#805446", "#537679", "#53632C", "#784E60")
NEAR_DIFFERENCE = {"tempo": 3.0, "duration_min": 0.15}


@st.cache_data(show_spinner=False, max_entries=16)
def genre_statistics(rows: pd.DataFrame, features: tuple[str, ...]) -> pd.DataFrame:
    parts = []
    for feature in features:
        groups = rows.groupby("track_genre", sort=True)[feature]
        table = groups.agg(count="count", median="median")
        table["q1"] = groups.quantile(0.25)
        table["q3"] = groups.quantile(0.75)
        table["iqr"] = table.q3 - table.q1
        table["feature"] = feature
        parts.append(table.reset_index())
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def pairwise_statistics(summary: pd.DataFrame, genres: list[str]) -> pd.DataFrame:
    results = []
    for feature, group in summary.groupby("feature", sort=False):
        lookup = group.set_index("track_genre")
        for genre_a, genre_b in combinations(genres, 2):
            a, b = lookup.loc[genre_a], lookup.loc[genre_b]
            results.append({
                "特徴量": LABELS[feature], "単位": UNITS[feature],
                "ジャンルA": genre_a, "ジャンルB": genre_b,
                "中央値A": a["median"], "中央値B": b["median"],
                "中央値の差": abs(a["median"] - b["median"]),
                "IQR_A": a.iqr, "IQR_B": b.iqr, "IQRの差": abs(a.iqr - b.iqr),
            })
    return pd.DataFrame(results)


def summary_for_display(summary: pd.DataFrame) -> pd.DataFrame:
    table = summary.copy()
    table["feature"] = table.feature.map(lambda feature: f"{LABELS[feature]}（{UNITS[feature]}）")
    return table[["feature", "track_genre", "count", "median", "q1", "q3", "iqr"]].rename(columns={
        "track_genre": "ジャンル", "feature": "特徴量", "count": "曲数",
        "median": "中央値", "q1": "第1四分位数", "q3": "第3四分位数", "iqr": "IQR",
    })


FEATURE_ENDS = {
    "tempo": ("ゆっくり", "速い"),
    "energy": ("穏やか", "力強い"),
    "valence": ("落ち着いた響き", "明るい響き"),
    "danceability": ("控えめなノリ", "踊りやすい"),
    "acousticness": ("アコースティック感が少ない", "アコースティック感が強い"),
    "instrumentalness": ("歌・声が入る傾向", "楽器中心の傾向"),
    "speechiness": ("話し声が少ない", "話し声が多い"),
    "duration_min": ("短い", "長い"),
}


def format_value(value: float, feature: str) -> str:
    if feature == "tempo":
        return f"{value:.0f} BPM"
    if feature == "duration_min":
        return f"{value:.2f}".rstrip("0").rstrip(".") + "分"
    return f"{value:.0%}"


def format_interval(start, end, feature):
    if feature == "tempo":
        return f"{start:g}〜{end:g} BPM"
    if feature == "duration_min":
        return f"{start:g}〜{end:g}分"
    return f"{start * 100:.0f}〜{end * 100:.0f}%"


def distribution_bins(rows: pd.DataFrame, feature: str, song_value: float | None):
    """全ジャンルで区切りをそろえ、点の大きさをジャンル内の曲の割合にする。"""
    values = rows[feature]
    if UNITS[feature] == "0〜1":
        centers = np.arange(11) / 10
        edges = np.r_[0.0, (np.arange(10) + 0.5) / 10, 1.0]
        low, high = -0.05, 1.05
    else:
        low, high = float(values.min()), float(values.max())
        if song_value is not None:
            low, high = min(low, song_value), max(high, song_value)
        # 目盛りに点の中心を合わせる。広い範囲では間隔を広げて重なりを抑える。
        base_step = 10 if feature == "tempo" else 0.5
        step = max(1, ceil((high - low) / (24 * base_step))) * base_step
        first = floor(low / step + 0.5)
        last = floor(high / step + 0.5)
        centers = np.arange(first, last + 1) * step
        edges = (np.arange(first, last + 2) - 0.5) * step
        low, high = float(edges[0]), float(edges[-1])
    points = []
    for genre, group in rows.groupby("track_genre", sort=False):
        counts, _ = np.histogram(group[feature], bins=edges)
        for index, count in enumerate(counts):
            start, end = max(0, edges[index]), edges[index + 1]
            closed = index == len(counts) - 1
            points.append({
                "start": start, "end": end, "closed": closed,
                "genre": genre,
                "mid": centers[index],
                "share": count / len(group),
                "count": int(count),
                "interval": format_interval(start, end, feature),
            })
    return pd.DataFrame(points), [low, high]


def comparison_colors(choices: list[str]) -> dict[str, str]:
    other = iter(OTHER_COLORS)
    return {genre: GENRE_COLORS[genre] if genre in GENRE_COLORS else next(other) for genre in choices}


def comparison_takeaway(typical: pd.Series, feature: str) -> str | None:
    if len(typical) < 2:
        return None

    tolerance = NEAR_DIFFERENCE.get(feature, 0.03)
    lowest, highest = typical.min(), typical.max()
    same = "ほぼ同じ速さ" if feature == "tempo" else f"{LABELS[feature]}はほぼ同じ"
    if highest - lowest <= tolerance:
        return f"比べたジャンル同士は、{same}です。"

    from_low = typical - lowest
    from_high = highest - typical
    low_genres = typical.index[(from_low <= tolerance) & (from_low <= from_high)].tolist()
    high_genres = typical.index[(from_high <= tolerance) & (from_high < from_low)].tolist()
    low, high = FEATURE_ENDS[feature]
    low_text = "・".join(low_genres)
    high_text = "・".join(high_genres)
    if len(high_genres) > 1 and len(low_genres) == 1:
        return f"**{high_text}** は{same}で、**{low_text}** は「{low}」寄りです。"
    if len(low_genres) > 1 and len(high_genres) == 1:
        return f"**{low_text}** は{same}で、**{high_text}** は「{high}」寄りです。"
    return f"比べた中では **{low_text}** が「{low}」寄り、**{high_text}** が「{high}」寄りです。"


def pick_dot():
    selected = st.session_state["_genre_chart"]["selection"]["band"]
    if selected:
        point = selected[-1]
        st.session_state["_genre_explore"] = point["genre"]
        st.session_state["_genre_band"] = point["interval"]


def render_distribution(points, domain, colors, feature, song_value):
    tick_format = {"tempo": ".0f", "duration_min": ".1f"}.get(feature, ".0%")
    axis_unit = {"tempo": "BPM", "duration_min": "分"}.get(feature, "%")
    scale = {"domain": domain, "nice": False}
    x = {
        "field": "mid", "type": "quantitative", "scale": scale,
        "title": f"{LABELS[feature]}（{axis_unit}）",
        "axis": {
            "values": points.mid.unique().tolist(), "format": tick_format,
            "grid": False, "domainColor": "#80978D", "tickColor": "#80978D",
            "labelFontSize": 15, "labelColor": "#e6ebf2", "labelSeparation": 12,
            "titleFontSize": 16, "titleColor": "#e6ebf2", "titlePadding": 16,
            "labelPadding": 8, "labelOverlap": "greedy", "labelFlush": False,
        },
    }
    y = {
        "field": "genre", "type": "nominal", "sort": list(colors), "title": None,
        "axis": {"grid": True, "gridColor": "#393d47", "domain": False,
                 "labelFontSize": 16, "labelFontWeight": 600, "labelColor": "#f4f6f8",
                 "labelPadding": 16, "labelOverlap": False, "ticks": False},
    }
    layers = [
        {
            "name": "dots",
            "mark": {"type": "point", "filled": True, "opacity": 1, "cursor": "pointer"},
            "encoding": {
                "x": x,
                "y": y,
                "color": {
                    "field": "genre", "type": "nominal", "legend": None,
                    "scale": {"domain": list(colors), "range": list(colors.values())},
                },
                "size": {
                    "field": "share", "type": "quantitative", "legend": None,
                    "scale": {"domain": [0, 1], "range": [16, 1764]},
                },
                "tooltip": [
                    {"field": "genre", "title": "ジャンル"},
                    {"field": "interval", "title": LABELS[feature]},
                    {"field": "share", "type": "quantitative", "format": ".1%", "title": "このジャンルでの割合"},
                    {"field": "count", "type": "quantitative", "title": "曲数"},
                ],
            },
        },
    ]
    if song_value is not None:
        orange = "#ffae69"
        layers.insert(0, {
            "data": {"values": [{"song": song_value}]},
            "mark": {"type": "rule", "color": orange, "strokeDash": [7, 4], "strokeWidth": 3},
            "encoding": {"x": {**x, "field": "song"}},
        })
        align_right = song_value > sum(domain) / 2
        layers.append({
            "data": {"values": [{"song": song_value, "label": f"基準曲 {format_value(song_value, feature)}"}]},
            "mark": {"type": "text", "color": orange, "fontWeight": "bold", "fontSize": 16,
                     "align": "right" if align_right else "left", "baseline": "bottom",
                     "dx": -8 if align_right else 8, "dy": -8},
            "encoding": {"x": {**x, "field": "song"}, "y": {"value": 0},
                         "text": {"field": "label"}},
        })
    chart = {
        "height": max(192, len(colors) * 64), "layer": layers,
        "config": {"view": {"stroke": None}},
        "params": [{"name": "band", "views": ["dots"],
                    "select": {"type": "point", "fields": ["genre", "interval"], "toggle": False}}],
    }
    st.vega_lite_chart(points, chart, width="stretch", key="_genre_chart", on_select=pick_dot)


def tracks_in_band(rows, feature, point):
    values = rows[feature]
    upper = values.le(point.end) if point.closed else values.lt(point.end)
    matches = rows.loc[rows.track_genre.eq(point.genre) & values.ge(point.start) & upper]
    return matches.sort_values(feature, kind="stable")


def request_search(genre):
    st.session_state["pending_search_genre"] = genre


def render_explorer(rows, points, choices, feature):
    # 選択専用の2欄に限定し、曲名検索のカーソルは変えない。
    st.html("""
        <style>
        :is(.st-key-_genre_explore, .st-key-_genre_band) [data-baseweb="select"],
        :is(.st-key-_genre_explore, .st-key-_genre_band) [data-baseweb="select"] * {
            cursor: pointer !important;
            caret-color: transparent !important;
        }
        </style>
    """)
    picker, ranges, action = st.columns([2, 3, 2], gap="small", vertical_alignment="bottom")
    with picker:
        explore = st.selectbox("探すジャンル", choices, key="_genre_explore", filter_mode=None)
    options = points.loc[points.genre.eq(explore)]
    with ranges:
        bands = ["すべて", *options.interval]
        if st.session_state.get("_genre_band") not in bands:
            st.session_state.pop("_genre_band", None)
        interval = st.selectbox(f"{LABELS[feature]}の範囲", bands, key="_genre_band", filter_mode=None)
    if interval == "すべて":
        with action:
            st.button(f"{explore} の曲を検索", key="_genre_open_tracks", type="primary",
                      icon=":material/arrow_forward:", icon_position="right", width="stretch",
                      on_click=request_search, args=(explore,))
        return explore

    point = options.loc[options.interval.eq(interval)].iloc[0]
    matches = tracks_in_band(rows, feature, point)
    labels = {row.track_id: f"{row.track_name} / {row.artists}　{format_value(getattr(row, feature), feature)}"
              for row in matches.itertuples()}
    with action:
        st.markdown(f"**{len(matches):,} 曲**（{point.share:.1%}）")
    results, choose = st.columns([5, 2], vertical_alignment="bottom")
    with results:
        track_id = st.selectbox("候補から曲を選ぶ", list(labels), format_func=labels.get,
                                key="_genre_candidate", index=None, placeholder="曲名・アーティスト名で絞り込み")
    with choose:
        if st.button("基準曲にする", type="primary", disabled=track_id is None,
                     key="_genre_select_track", width="stretch"):
            st.session_state["selected_track_id"] = track_id
            st.rerun()
    if track_id is not None:
        from music_app.artwork import tile, artwork
        st.html(tile(matches.loc[matches.track_id.eq(track_id)].iloc[0], artwork([track_id])))
    return explore


def song_position(values: pd.Series, value: float, feature: str) -> str:
    lower = int(values.lt(value).sum())
    higher = int(values.gt(value).sum())
    if lower > higher:
        return f"このジャンルの {lower:,} / {len(values):,} 曲より「{FEATURE_ENDS[feature][1]}」側です。"
    if higher > lower:
        return f"このジャンルの {higher:,} / {len(values):,} 曲より「{FEATURE_ENDS[feature][0]}」側です。"
    return f"このジャンルでは、これより値が小さい曲と大きい曲が同じ数です（各{lower:,}曲）。"


def render_details(catalog, choices, feature, explore, song_value):
    details = st.expander("詳しいデータを見る", key="_genre_details", on_change="rerun")
    if not details.open:
        return

    with details:
        rows = catalog.genre_rows[catalog.genre_rows.track_genre.isin(choices)]
        summary = genre_statistics(rows, catalog.features)
        current = summary.loc[summary.feature.eq(feature)]
        takeaway = comparison_takeaway(current.set_index("track_genre")["median"].dropna(), feature)
        if takeaway:
            st.markdown(takeaway)
        if song_value is not None:
            values = rows.loc[rows.track_genre.eq(explore), feature].dropna()
            if not values.empty:
                st.markdown(f"**{explore}**　{song_position(values, song_value, feature)}")
        if UNITS[feature] == "0〜1":
            st.caption("グラフでは0〜1の指標を0〜100%で表示しています。表とCSVでは0〜1の値を使います。")
        st.caption("中央値は曲を値順に並べたときの真ん中の値です。IQRは真ん中50%の幅です。")
        st.caption("画面の説明では、真ん中の値の差が3 BPM以内、曲の長さなら9秒以内、0〜1の指標なら0.03以内を「ほぼ同じ」の目安にしています。")
        show_all = st.toggle("すべての特徴を表示", key="_genre_show_all")
        visible = summary if show_all else current
        table = summary_for_display(visible)
        formats = {
            column: st.column_config.NumberColumn(format="%.2f")
            for column in ("中央値", "第1四分位数", "第3四分位数", "IQR")
        }
        st.dataframe(table, hide_index=True, width="stretch", column_config=formats)
        table_export, pairs_export = st.columns(2) if len(choices) > 1 else (st.container(), None)
        with table_export:
            st.download_button("表示中の表をCSVで保存", table.to_csv(index=False).encode("utf-8-sig"),
                               "genre_statistics.csv", "text/csv", key="_genre_download", width="stretch")
        if len(choices) > 1:
            pairs = pairwise_statistics(summary, choices)
            with pairs_export:
                st.download_button("ジャンル間の差をCSVで保存", pairs.to_csv(index=False).encode("utf-8-sig"),
                                   "genre_pairwise.csv", "text/csv", key="_genre_pairs_download", width="stretch")
                st.caption("選んだジャンルを2つずつ組み合わせ、全特徴の値と差を保存します。")
        st.markdown("出典：[Spotify Tracks Dataset](https://huggingface.co/datasets/maharshipandya/spotify-tracks-dataset)")


def render_genre_comparison(catalog: Catalog):
    if "pending_search_genre" in st.session_state:
        st.switch_page("pages/曲の検索・選択.py")
    st.title("ジャンル比較")
    genres = sorted(catalog.genre_rows.track_genre.unique())
    if not genres:
        st.info("このデータにはジャンル情報がありません。標準データに戻すと比較できます。")
        return
    if not catalog.features:
        st.info("このデータには、比較できる音の特徴がありません。")
        return

    song = selected_track(catalog.tracks)
    search_page = "pages/曲の検索・選択.py"
    with st.container(horizontal=True, vertical_alignment="center", gap="xsmall"):
        reference = f"{song['track_name']} / {song['artists']}" if song else "未選択"
        st.caption(f"基準曲：{reference}", width="content")
        st.page_link(search_page, label="選び直す" if song else "曲の検索画面で選ぶ")

    if song:
        own_genres = catalog.genre_rows.loc[
            catalog.genre_rows.track_id.eq(song["track_id"]), "track_genre"
        ].unique().tolist()
        filled = not own_genres and song.get("genre_source") in ADDED_GENRE_SOURCES and song.get("genres") in genres
        if filled:  # 追加曲で、アーティスト単位でジャンルを付けた曲
            own_genres = [song["genres"]]
            how = {"アーティストから補完": "元データの同じアーティストの曲から補ったもの",
                   "Wikidataから付与": "Wikidata のアーティスト情報から付けたもの"}.get(song["genre_source"], "アーティスト単位で判断して付けたもの")
            st.caption(f"この曲のジャンル「{song['genres']}」は、{how}です（ジャンル比較の集計には含めていません）。")
        if own_genres:
            if st.button("この曲が入っているジャンルを比べる", key="_genre_use_selected", type="tertiary"):
                st.session_state["genre_choices"] = own_genres[:12]
        else:
            st.caption("基準曲のジャンルは未登録です。")

    defaults = [genre for genre in DEFAULT_GENRES if genre in genres] or genres[:3]
    previous = st.session_state.get("genre_choices", defaults)
    st.session_state["genre_choices"] = [genre for genre in previous if genre in genres][:12]
    left, right = st.columns([3, 2], gap="small")
    with left:
        choices = st.multiselect("比べたいジャンル", genres, key="genre_choices", max_selections=12)
    with right:
        feature = st.selectbox("どんな音を比べる？", catalog.features, format_func=LABELS.get, key="_genre_feature")
    if not choices:
        st.info("比較したいジャンルを1つ以上選んでください。")
        return

    colors = comparison_colors(choices)
    rows = catalog.genre_rows.loc[catalog.genre_rows.track_genre.isin(choices),
                                  ["track_genre", "track_id", "track_name", "artists", feature]].dropna(subset=[feature])
    song_value = song.get(feature) if song else None
    if rows.empty:
        st.info("選んだジャンルには、この特徴のデータがありません。")
        points = pd.DataFrame(columns=["genre", "interval"])
    else:
        available = set(rows.track_genre)
        missing = [genre for genre in choices if genre not in available]
        points, domain = distribution_bins(rows, feature, song_value)
        points = points.loc[points["count"].gt(0)]
        with st.container(gap="small"):
            if song and song_value is None:
                st.caption("選んだ曲には、この特徴の値が収録されていません。")
            st.caption("点を選ぶと、その範囲の曲を探せます。点の大きさはジャンル内の曲の割合です。")
            render_distribution(points, domain, colors, feature, song_value)
            if missing:
                st.caption("この特徴のデータがないジャンル：" + "、".join(missing))

    explore = render_explorer(rows, points, choices, feature)
    render_details(catalog, choices, feature, explore, song_value)
