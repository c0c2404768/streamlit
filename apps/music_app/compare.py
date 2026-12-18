"""小林担当：似ている曲との人気度比較。

選んだ曲と音が似ている3曲を、レーダーチャートと人気度で並べる。
「人気度との関係」の分析（音の特徴から人気度はほとんど説明できない）を、選んだ曲で確かめるためのページ。
レーダーチャートは、似ている曲の計算に使っている4つの特徴（テンポ・力強さ・明るさ・ノリの良さ）にそろえる。
この4つは追加曲（Tunebat）も含めて全曲に値があり、残りの特徴は追加曲の98%で値がないため使わない。
"""
import base64
import re
from html import escape

import numpy as np
import pandas as pd
import streamlit as st

from music_app.data import CORE_FEATURES, REGIONS, Catalog, LABELS, japanese_mask
from music_app.genre_names import genre_label
from music_app.search import tracks_in_genre
from music_app.selection import selected_track
from music_app.similar import show_player, spotify_search_url, spotify_url
from music_app.similar import similarity_matrix

RADAR = CORE_FEATURES
ALL_GENRES = "__all__"
SHOW = 3
SONG_COLOR, SIMILAR_COLOR = "#C55A11", "#2E7D6B"  # アクセント（選んだ曲）・メイン（似ている曲）
SHORT_LABELS = {"danceability": "ノリ"}  # 小さい図では横幅が足りないので短くする


def find_similar_in(catalog: Catalog, track_id: str, genre: str | None = None, n: int = SHOW,
                    region: str = "all") -> pd.DataFrame:
    """選んだ曲にコサイン類似度が高い順で n 曲。genre を指定すると、そのジャンルの曲だけから選ぶ。
    region が "japan" なら日本のアーティスト、"overseas" なら海外のアーティストの曲だけから選ぶ。
    選んだ曲そのものと、曲名・アーティストが同じ別バージョンは除く。"""
    tracks = catalog.tracks
    positions = np.flatnonzero(tracks.track_id.to_numpy() == track_id)
    if len(positions) == 0:
        return tracks.iloc[0:0]
    matrix = similarity_matrix(tracks)
    base = tracks.iloc[positions[0]]
    scores = pd.Series(matrix @ matrix[positions[0]], index=tracks.index)
    keep = ~(tracks._title.eq(base._title) & tracks._artist.eq(base._artist))
    if genre is not None:
        keep &= tracks.index.isin(tracks_in_genre(catalog, genre).index)
    if region != "all":
        japan = japanese_mask(tracks)
        keep &= japan if region == "japan" else ~japan
    candidates = tracks.loc[keep].assign(similarity=scores[keep])
    return (candidates.sort_values(["similarity", "popularity"], ascending=[False, False], kind="stable")
            .drop_duplicates(["_title", "_artist"]).head(n))


def radar_values(tracks: pd.DataFrame, song) -> list[float]:
    """4特徴を0〜1にそろえる（テンポだけは全曲の最大値で割る）。"""
    tempo_max = float(tracks.tempo.max()) or 1.0
    return [min(max(float(song[f]) / (tempo_max if f == "tempo" else 1.0), 0.0), 1.0) for f in RADAR]


def radar_svg(tracks: pd.DataFrame, song, color: str, base=None, max_width: int = 320, small: bool = False) -> str:
    """1曲分のレーダーチャートをSVGで作る。viewBox で縦横比を保ったまま枠の幅に合わせて縮むので、
    サイドバーを開いて列が狭くなっても図がはみ出さない。base を渡すと選んだ曲の形を灰色の点線で重ねる。"""
    # 小さい図は枠が狭いので、図形を大きめ・文字を相対的に大きくして、縮んでも項目名が読めるようにする
    # 小さい図は左の「ノリ」より右の「力強さ」が長いので、中心を少し左に寄せて余白を減らす
    width, height, radius, font, cx = (290, 206, 80, 17, 142) if small else (300, 200, 62, 14, 150)
    cy = height / 2
    angles = np.pi / 2 - 2 * np.pi * np.arange(len(RADAR)) / len(RADAR)

    def point(value, angle):
        return cx + value * radius * np.cos(angle), cy - value * radius * np.sin(angle)

    def polygon(values):
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in (point(v, a) for v, a in zip(values, angles)))

    parts = [f'<polygon points="{polygon([r] * len(RADAR))}" fill="none" stroke="#D9D9D9" stroke-width="1"/>'
             for r in (0.5, 1.0)]
    parts += [f'<line x1="{cx}" y1="{cy}" x2="{x:.1f}" y2="{y:.1f}" stroke="#E6E6E6" stroke-width="1"/>'
              for x, y in (point(1.0, a) for a in angles)]
    for feature, angle in zip(RADAR, angles):
        x, y = point(1.16, angle)
        c = np.cos(angle)
        anchor = "middle" if abs(c) < 0.2 else ("start" if c > 0 else "end")
        parts.append(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" dominant-baseline="middle" '
                     f'font-size="{font}" fill="#555">{escape(SHORT_LABELS.get(feature, LABELS[feature]) if small else LABELS[feature])}</text>')
    if base is not None:
        parts.append(f'<polygon points="{polygon(radar_values(tracks, base))}" fill="none" stroke="#9A9A9A" '
                     f'stroke-width="1.5" stroke-dasharray="4 3"/>')
    values = radar_values(tracks, song)
    parts.append(f'<polygon points="{polygon(values)}" fill="{color}" fill-opacity="0.12" stroke="{color}" stroke-width="2.5"/>')
    for feature, value, angle in zip(RADAR, values, angles):
        x, y = point(value, angle)
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{color}">'
                     f'<title>{escape(LABELS[feature])}：{value:.2f}</title></circle>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
           f'font-family="sans-serif">{"".join(parts)}</svg>')
    # 画像として埋め込む（st.html はSVGを取り除くため）。幅100%で縦横比を保ったまま縮む
    data = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return (f'<img src="data:image/svg+xml;base64,{data}" alt="レーダーチャート" '
            f'style="width:100%;max-width:{max_width}px;height:auto;display:block;margin:0 auto">')


def listen_url(row) -> str:
    """Spotify で聴くためのアドレス。貼り付けで追加した曲（Spotify のIDなし）は、曲名での検索ページにする。"""
    if re.fullmatch(r"[A-Za-z0-9]{22}", str(row["track_id"])):
        return spotify_url(row["track_id"])
    return spotify_search_url(f"{row['track_name']} {row['artists']}")


def popularity_text(value) -> str:
    return "—" if value is None or pd.isna(value) else f"{int(value)}"


def big_number(label: str, value: str, color: str, size: str = "3.2rem", note: str = ""):
    note_html = f'<div style="font-size:.85rem;color:#666">{escape(note)}</div>' if note else ""
    st.html(f'<div style="text-align:center;line-height:1.15">'
            f'<div style="font-size:.95rem;color:#555">{escape(label)}</div>'
            f'<div style="font-size:{size};font-weight:700;color:{color}">{escape(value)}</div>{note_html}</div>')


def song_header(song, fixed: bool = False):
    """曲名とアーティスト・ジャンル。fixed=True のときは高さをそろえ（長い名前は「…」で省略）、3つのカードの下端をそろえる。"""
    if not fixed:
        st.markdown(f"**{escape(str(song['track_name']))}**")
        st.caption(f"{song['artists']}　／　{song['genres']}")
        return
    clamp = "display:-webkit-box;-webkit-box-orient:vertical;overflow:hidden;"
    st.html(f'<div style="height:6.4em;line-height:1.45" title="{escape(str(song["track_name"]))} / {escape(str(song["artists"]))}">'
            f'<div style="{clamp}-webkit-line-clamp:2;font-weight:700">{escape(str(song["track_name"]))}</div>'
            f'<div style="{clamp}-webkit-line-clamp:2;font-size:.85rem;color:#777;margin-top:.2em">'
            f'{escape(str(song["artists"]))}　／　{escape(str(song["genres"]))}</div></div>')


def summary_text(count: int, own, average) -> str:
    """選んだ曲の人気度を、似た曲の平均人気度と比べた文にする。"""
    if own is None or pd.isna(own) or pd.isna(average):
        return ""
    diff = round(own - average)
    head = f"似た特徴をもつ{count}曲の平均人気度と比べて、{abs(diff)} の差があります。" if diff else \
        f"似た特徴をもつ{count}曲の平均人気度とほぼ同じです。"
    if diff >= 10:
        tail = "あなたが選んだ曲は、似た特徴をもつ曲の中でもかなり人気のある曲です。"
    elif diff > 0:
        tail = "あなたが選んだ曲は、似た特徴をもつ曲の中でも人気のある曲です。"
    elif diff <= -10:
        tail = "あなたが選んだ曲は、似た特徴をもつ曲の中では人気度が低いようです。"
    elif diff < 0:
        tail = "あなたが選んだ曲は、似た特徴をもつ曲の人気度と近い値です。"
    else:
        tail = "あなたが選んだ曲は、似た特徴をもつ曲の中でちょうど平均くらいの人気度です。"
    return head + tail


def render_compare(catalog: Catalog):
    st.title("似ている曲との人気度比較")
    st.caption("音が似ている曲どうしでも、人気度は大きく違うことがあります。選んだ曲と、音が近い3曲の人気度を比べます。")
    st.caption("比べる理由：このアプリは人気度を使わずに音だけで似た曲を探します。その曲が有名か、まだあまり知られていないかを確かめて、"
               "「知らない曲と出会えるか」の目安にするためのページです。")
    tracks = catalog.tracks
    song = selected_track(tracks)
    if song is None:
        st.info("まだ曲が選ばれていません。「曲の検索・選択」で基準にする曲を選んでください。")
        if st.button("曲を検索して選ぶ", icon=":material/search:", type="primary", key="_compare_search"):
            st.switch_page("pages/曲の検索・選択.py")
        st.stop()

    left, right = st.columns([3, 2], gap="medium")
    with left, st.container(border=True):
        genres = sorted(catalog.genre_rows.track_genre.unique())
        picker, region_picker = st.columns(2)
        genre = picker.selectbox("ジャンル", [ALL_GENRES, *genres], key="_compare_genre", label_visibility="collapsed",
                                 format_func=lambda g: "すべてのジャンル" if g == ALL_GENRES else genre_label(g))
        region = region_picker.selectbox("アーティスト", list(REGIONS), key="_compare_region", label_visibility="collapsed",
                                         format_func=REGIONS.get)
        similar = find_similar_in(catalog, song["track_id"], None if genre == ALL_GENRES else genre, region=region)
        if similar.empty:
            st.info("この条件には比べられる曲がありません。ジャンルかアーティストの条件を変えてください。")
        else:
            for column, (_, row) in zip(st.columns(SHOW), similar.iterrows()):
                with column, st.container(border=True):
                    song_header(row, fixed=True)
                    st.html(radar_svg(tracks, row, SIMILAR_COLOR, base=song, max_width=240, small=True))
                    big_number("人気度", popularity_text(row.popularity), SIMILAR_COLOR, "2rem",
                               f"類似度 {row.similarity:.2f}")
                    st.link_button("聴く", listen_url(row), icon=":material/play_circle:", width="stretch")
            average = similar.popularity.mean()
            gap = "" if pd.isna(average) or pd.isna(song.get("popularity")) else (
                f"選んだ曲より {abs(song['popularity'] - average):.0f} {'低い' if average < song['popularity'] else '高い'}"
                if round(abs(song["popularity"] - average)) else "選んだ曲とほぼ同じ")
            where = "すべてのジャンル" if genre == ALL_GENRES else genre_label(genre)
            if region != "all":
                where += "・" + REGIONS[region]
            big_number(f"似ている{len(similar)}曲の平均人気度：{where}",
                       "—" if pd.isna(average) else f"{average:.0f}", SIMILAR_COLOR, "4rem", gap)
            st.caption("灰色の点線は選んだ曲の形です。形が重なるほど音が似ています。")
            st.markdown("##### この画面で試聴する")
            pick = st.selectbox("試聴する曲", similar.track_id.tolist(), key="_compare_listen",
                                format_func=lambda i: similar.loc[similar.track_id.eq(i), "track_name"].iloc[0])
            heard = similar.loc[similar.track_id.eq(pick)].iloc[0]
            show_player(pick, f"{heard.track_name} {heard.artists}")

    with right, st.container(border=True):
        st.markdown("##### あなたが選んだ曲")
        song_header(song)
        st.html(radar_svg(tracks, song, SONG_COLOR))
        big_number("人気度", popularity_text(song.get("popularity")), SONG_COLOR, "4rem")
        st.link_button("Spotify で聴く", listen_url(song), icon=":material/play_circle:", width="stretch")
        show_player(song["track_id"], f"{song['track_name']} {song['artists']}")

    if not similar.empty:
        text = summary_text(len(similar), song.get("popularity"), similar.popularity.mean())
        if text:
            st.info(text)
