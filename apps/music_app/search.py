"""曲名・アーティスト検索、ページ分け、共通の選択状態への受け渡し。"""
import math
import re

import pandas as pd
import streamlit as st

from music_app.data import ADDED_GENRE_SOURCES, REGIONS, Catalog, normalize_text, tracks_in_region
from music_app.genre_names import genre_label
from music_app.history import record_pick, record_search
from music_app.similar import show_player
from music_app.selection import clear_selection, select_track, selected_track

PAGE_SIZE = 10
ALL_GENRES = "__all__"
UNREGISTERED = "__unregistered__"
# 検索欄を目立たせる：メインカラーの枠と少し大きな文字
SEARCH_BOX_STYLE = """<style>
.st-key-_search_box { border-color: #2E7D6B !important; border-width: 2px !important; background: #F3F8F6; }
.st-key-_search_query input { font-size: 1.15rem; padding-top: .7rem; padding-bottom: .7rem; }
[class*="st-key-_search_row_"] { border-bottom: 1px solid #E3EAE6; padding: .25rem 0; }
.st-key-_search_next_step { border-color: #2E7D6B !important; border-width: 3px !important; background: #EAF4F0; padding: .5rem 1rem; }
.st-key-_search_next_step h3 { color: #1F5F50; margin-bottom: 0; }
.st-key-_search_row_head { border-bottom: 2px solid #D3DDD8; }
.st-key-_search_row_head p { font-size: .85rem; color: #5F6B66; }
[class*="st-key-_search_row_off_"] { opacity: .22; }
[class*="st-key-_search_row_off_"]:hover { opacity: .4; }
</style>"""
ROW_WIDTHS = [3.2, 2.6, 2, 1, 1.5]  # 曲名・アーティスト・ジャンル・人気度・ボタン


def tracks_in_genre(catalog: Catalog, genre: str | None) -> pd.DataFrame:
    if genre is None:
        return catalog.tracks
    if genre == UNREGISTERED:
        return catalog.tracks.loc[catalog.tracks.genres.eq("未登録")]
    ids = catalog.genre_rows.loc[catalog.genre_rows.track_genre.eq(genre), "track_id"]
    hit = catalog.tracks.track_id.isin(ids)
    if "genre_source" in catalog.tracks:  # アーティストからジャンルを補った追加曲も、そのジャンルで探せるようにする
        hit |= catalog.tracks.genre_source.isin(ADDED_GENRE_SOURCES) & catalog.tracks.genres.eq(genre)
    return catalog.tracks.loc[hit]


def search_tracks(tracks: pd.DataFrame, query: str, order="一致順") -> pd.DataFrame:
    normalized = normalize_text(query)
    mask = pd.Series(True, index=tracks.index)
    for word in normalized.split():
        mask &= tracks._search.str.contains(word, regex=False, na=False)
    results = tracks.loc[mask].copy()
    if order == "曲名順":
        keys, ascending = ["_title", "_artist", "track_id"], [True, True, True]
    elif order == "人気度順" or not normalized:
        keys, ascending = ["popularity", "_title", "track_id"], [False, True, True]
    else:
        results["_rank"] = 2
        prefix = results._title.str.startswith(normalized) | results._artist.str.startswith(normalized)
        exact = results._title.eq(normalized) | results._artist.eq(normalized)
        results.loc[prefix, "_rank"] = 1
        results.loc[exact, "_rank"] = 0
        keys, ascending = ["_rank", "popularity", "_title", "track_id"], [True, False, True, True]
    return results.sort_values(keys, ascending=ascending, kind="stable", na_position="last")


def _md(text) -> str:
    """曲名などをそのまま表示するため、Markdown の記号を無効にする。"""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!|~<>:$])", r"\\\1", "" if pd.isna(text) else str(text))


def render_result_rows(catalog: Catalog, visible: pd.DataFrame, chosen_id: str | None):
    """検索結果を1行ずつ並べ、各行の「選ぶ」ボタンで基準の曲を決める（表のマス選択はしない）。
    曲を選んだあとは、ほかの行をかなり薄くしてボタンを押せないようにする。
    「選択中」をもう一度押すと選択を解除する。"""
    with st.container(key="_search_row_head"):
        for column, label in zip(st.columns(ROW_WIDTHS, vertical_alignment="center"), ["曲名", "アーティスト", "ジャンル", "人気度", ""]):
            column.markdown(f"**{label}**" if label else "")
    for number, (track_id, row) in enumerate(visible.iterrows()):
        picked = track_id == chosen_id
        locked = chosen_id is not None and not picked
        with st.container(key=f"_search_row_{'off_' if locked else ''}{number}"):
            title, artist, genre, popularity, action = st.columns(ROW_WIDTHS, vertical_alignment="center")
            gray = (lambda text: f":gray[{text}]") if locked else (lambda text: text)
            title.markdown(gray(f"**{_md(row.track_name)}**" if picked else _md(row.track_name)))
            artist.markdown(gray(_md(row.artists)))
            genre.markdown(gray(_md(row.genres)))
            popularity.markdown(gray("—" if pd.isna(row.popularity) else f"{row.popularity:.0f}"))
            if picked:
                if action.button("選択中", key=f"_pick_{track_id}", icon=":material/check:", type="primary",
                                 help="もう一度押すと選択を解除します", width="stretch"):
                    clear_selection()
                    st.toast("選択を解除しました。")
                    st.rerun()
            elif action.button("選ぶ", key=f"_pick_{track_id}", disabled=locked, width="stretch"):
                select_track(catalog.tracks, track_id)
                record_pick(track_id, row.track_name, row.artists)
                st.toast("基準にする曲を選択しました。ほかの画面でもこの曲を使えます。")
                st.rerun()


def reset_page():
    st.session_state["_search_page"] = 1


def on_query_change():
    """検索欄を変えたとき（Enter や欄の外をクリックしたとき）：1ページ目に戻し、履歴に残す。"""
    reset_page()
    record_search(st.session_state.get("_search_query", ""))


def move_page(step: int, pages: int):
    """「前へ」「次へ」ボタン用。1〜pages の範囲で1ページ動かす。"""
    current = st.session_state.get("_search_page", 1)
    st.session_state["_search_page"] = min(max(current + step, 1), pages)


NEXT_STEPS = (
    ("pages/似ている楽曲.py", "似ている楽曲", ":material/headphones:", "音が近い曲を見る"),
    ("pages/似ている曲の人気度.py", "人気度比較", ":material/compare_arrows:", "似た曲と人気度を比べる"),
    ("pages/ジャンル比較.py", "ジャンル比較", ":material/bar_chart:", "ジャンルの特徴と比べる"),
    ("pages/グループ分け.py", "グループ分け", ":material/scatter_plot:", "どのグループの曲か見る"),
)


def render_next_step(chosen):
    """曲を選んだあとに何をすればよいかを、候補の下に大きく出す。4つの分析ページへ進むボタンと「選び直す」を置く。"""
    if chosen is None:
        return
    with st.container(border=True, key="_search_next_step"):
        st.markdown(f"### 「{_md(chosen['track_name'])}」を選びました")
        st.markdown("**次は、見たいページを選んでください。**")
        for column, (path, label, icon, note) in zip(st.columns(len(NEXT_STEPS)), NEXT_STEPS):
            with column:
                if st.button(label, key=f"_next_{label}", icon=icon, type="primary", width="stretch"):
                    st.switch_page(path)
                st.caption(note)
        if st.button("選び直す", key="_search_reselect", icon=":material/refresh:"):
            clear_selection()
            st.rerun()


def render_search(catalog: Catalog):
    st.title("曲の検索・選択")
    st.caption("好きな曲を選んで、ジャンルの特徴や似ている楽曲を探す基準にします。")
    genres = sorted(catalog.genre_rows.track_genre.unique())
    genre_options = [ALL_GENRES, *genres]
    if catalog.tracks.genres.eq("未登録").any():
        genre_options.append(UNREGISTERED)
    if "pending_search_genre" in st.session_state:
        requested = st.session_state.pop("pending_search_genre")
        st.session_state["_search_genre"] = requested if requested in genre_options else ALL_GENRES
        st.session_state["_search_query"] = ""
        st.session_state["_search_only_added"] = False
        reset_page()
    if "_search_genre" not in st.session_state:
        st.session_state["_search_genre"] = st.session_state.get("search_genre", ALL_GENRES)
    if st.session_state["_search_genre"] not in genre_options:
        st.session_state["_search_genre"] = ALL_GENRES

    # 検索欄をいちばん上に大きく置き、どこで検索するかがすぐ分かるようにする
    st.html(SEARCH_BOX_STYLE)
    with st.container(border=True, key="_search_box"):
        st.markdown("#### 曲名・アーティストで探す")
        query = st.text_input("曲名・アーティストを検索", placeholder="例：元気を出して / 星野源 / Gen Hoshino", key="_search_query",
                              on_change=on_query_change, label_visibility="collapsed", icon=":material/search:")
        st.caption("大文字・小文字、全角・半角を区別しません。空白で区切ると、すべての語を含む曲を検索します。")

    # 絞り込みと並べ替えは、検索欄の下に横並びで小さめにまとめる
    left, middle, right = st.columns(3)
    genre = left.selectbox("ジャンルで絞る", genre_options, key="_search_genre", on_change=reset_page,
                           format_func=lambda value: "すべてのジャンル" if value == ALL_GENRES else "ジャンル未登録" if value == UNREGISTERED else genre_label(value))
    region = middle.selectbox("アーティスト", list(REGIONS), key="_search_region", on_change=reset_page,
                              format_func=REGIONS.get)
    order = right.selectbox("表示順", ["一致順", "人気度順", "曲名順"], key="_search_order", on_change=reset_page)
    st.session_state["search_genre"] = genre
    candidates = tracks_in_region(tracks_in_genre(catalog, None if genre == ALL_GENRES else genre), region)
    if catalog.tracks.data_sources.str.contains("Tunebat", regex=False, na=False).any():
        only_added = st.checkbox("追加したTunebatの曲だけ表示", key="_search_only_added", on_change=reset_page)
        if only_added:
            candidates = candidates.loc[candidates.data_sources.str.contains("Tunebat", regex=False, na=False)]
            st.caption("追加曲のジャンルはアーティスト単位で付けています（元データの同じアーティスト → Wikidata → アーティスト単位の判断の順）。"
                       "ジャンル比較の集計には含めていません。")
    results = search_tracks(candidates, query, order)
    st.write(f"検索結果 **{len(results):,}曲** ／ 全{len(catalog.tracks):,}曲")
    if results.empty:
        st.warning("該当する曲がありません。検索語を短くするか、ジャンルや追加曲の絞り込み条件を変えてください。")
        with st.container(border=True, key="_search_not_found"):
            st.markdown("**調べたい曲が見つからない場合は**")
            st.caption("Tunebat（曲の特徴を調べられるサイト）で曲のページを開き、Ctrl+A → Ctrl+C でコピーして貼り付けると、その曲を追加して調べられます。")
            if st.button("曲を追加する方法を見る", key="_search_add_song", icon=":material/add_circle:", type="primary"):
                st.switch_page("pages/曲を追加する.py")
    else:
        pages = math.ceil(len(results) / PAGE_SIZE)
        if st.session_state.get("_search_page", 1) > pages:
            st.session_state["_search_page"] = 1
        page = st.session_state.get("_search_page", 1)
        start = (page - 1) * PAGE_SIZE
        visible = results.iloc[start:start + PAGE_SIZE].set_index("track_id", drop=False)
        st.caption(f"{start + 1:,}〜{min(start + PAGE_SIZE, len(results)):,}曲目を表示（1ページ {PAGE_SIZE}曲）")
        chosen = selected_track(catalog.tracks)
        render_result_rows(catalog, visible, None if chosen is None else chosen["track_id"])
        # ページ送り：前へ／ページ番号／次へ を結果の下にまとめる
        back, number, total, forward = st.columns([1.2, 1, 1, 1.2], vertical_alignment="center")
        back.button("前へ", key="_search_prev", icon=":material/chevron_left:", width="stretch",
                    disabled=page <= 1, on_click=move_page, args=(-1, pages))
        number.number_input("ページ", min_value=1, max_value=pages, step=1, key="_search_page", label_visibility="collapsed")
        total.markdown(f"／ {pages:,}ページ")
        forward.button("次へ", key="_search_next", icon=":material/chevron_right:", width="stretch",
                       disabled=page >= pages, on_click=move_page, args=(1, pages))
    song = selected_track(catalog.tracks)
    render_next_step(song)
    st.divider()
    st.subheader("現在選択している曲")
    if song is None:
        st.info("検索結果から、曲の右にある「選ぶ」を押してください。")
    else:
        st.write(f"**{song['track_name']}**")
        st.write(song["artists"])
        st.caption(f"アルバム：{song['album_name']}　／　ジャンル：{song['genres']}")
        st.caption("出典：" + song["data_sources"])
        if song.get("popularity") is not None:
            st.caption(f"人気度：{song['popularity']:g} / 100")
        show_player(song["track_id"], f"{song['track_name']} {song['artists']}")
        if st.button("曲の選択を解除", key="_search_clear"):
            clear_selection()
            st.rerun()
