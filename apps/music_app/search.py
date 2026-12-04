"""曲名・アーティスト検索、ページ分け、共通の選択状態への受け渡し。"""
import math

import pandas as pd
import streamlit as st

from music_app.data import ADDED_GENRE_SOURCES, Catalog, normalize_text
from music_app.genre_names import genre_label
from music_app.selection import clear_selection, select_track, selected_track

PAGE_SIZE = 25
ALL_GENRES = "__all__"
UNREGISTERED = "__unregistered__"
LOCKED_PICKED = "background-color: #E2F0EB; color: #1A1C1B; font-weight: 700"  # 選んだ曲の行
LOCKED_OTHER = "color: #A3ADA8"                                                # 選べない行（薄い灰色）
# 検索欄を目立たせる：メインカラーの枠と少し大きな文字
SEARCH_BOX_STYLE = """<style>
.st-key-_search_box { border-color: #2E7D6B !important; border-width: 2px !important; background: #F3F8F6; }
.st-key-_search_query input { font-size: 1.15rem; padding-top: .7rem; padding-bottom: .7rem; }
</style>"""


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


def reset_page():
    st.session_state["_search_page"] = 1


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
                              on_change=reset_page, label_visibility="collapsed", icon=":material/search:")
        st.caption("大文字・小文字、全角・半角を区別しません。空白で区切ると、すべての語を含む曲を検索します。")

    # 絞り込みと並べ替えは、検索欄の下に横並びで小さめにまとめる
    left, right = st.columns(2)
    genre = left.selectbox("ジャンルで絞る", genre_options, key="_search_genre", on_change=reset_page,
                           format_func=lambda value: "すべてのジャンル" if value == ALL_GENRES else "ジャンル未登録" if value == UNREGISTERED else genre_label(value))
    order = right.selectbox("表示順", ["一致順", "人気度順", "曲名順"], key="_search_order", on_change=reset_page)
    st.session_state["search_genre"] = genre
    candidates = tracks_in_genre(catalog, None if genre == ALL_GENRES else genre)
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
    else:
        pages = math.ceil(len(results) / PAGE_SIZE)
        if st.session_state.get("_search_page", 1) > pages:
            st.session_state["_search_page"] = 1
        page = st.number_input("ページ", min_value=1, max_value=pages, step=1, key="_search_page")
        start = (page - 1) * PAGE_SIZE
        visible = results.iloc[start:start + PAGE_SIZE].set_index("track_id", drop=False)
        st.caption(f"{start + 1:,}〜{min(start + PAGE_SIZE, len(results)):,}曲目 ／ {pages:,}ページ")
        table = visible[["track_name", "artists", "album_name", "genres", "popularity", "data_sources"]].rename(columns={
            "track_name": "曲名", "artists": "アーティスト", "album_name": "アルバム", "genres": "ジャンル", "popularity": "人気度", "data_sources": "出典",
        })
        chosen = selected_track(catalog.tracks)
        if chosen is not None:
            # 1曲選んだあとは表を「選べない状態」にする：チェック欄を消し、選んだ曲以外の行を薄い灰色にする
            chosen_id = chosen["track_id"]
            locked = table.set_index(visible.index)
            locked.insert(0, "選択", ["✓" if i == chosen_id else "" for i in locked.index])
            styled = locked.style.apply(
                lambda row: [LOCKED_PICKED if row.name == chosen_id else LOCKED_OTHER] * len(row), axis=1
            ).format({"人気度": "{:.0f}"}, na_rep="")
            st.dataframe(styled, hide_index=True, width="stretch", key="_search_locked")
            note, button = st.columns([3, 1], vertical_alignment="center")
            note.caption(f"「{chosen['track_name']}」を選択中です。ほかの曲を選ぶときは「選び直す」を押してください。")
            if button.button("選び直す", key="_search_reselect", icon=":material/refresh:", width="stretch"):
                clear_selection()
                st.rerun()
        else:
            # 表の行をクリックすると、その曲をそのまま基準の曲にする（左端のチェック欄でも選べる）
            # 検索結果やページが変わったら表を作り直し、前の選択が別の曲に当たらないようにする
            table_key = "_search_table_" + str(abs(hash(tuple(visible.index))))
            event = st.dataframe(table, hide_index=True, width="stretch", key=table_key,
                                 on_select="rerun", selection_mode="single-row")
            rows = event.selection.rows
            picked = visible.index[rows[0]] if rows else None
            # クリックが変わったときだけ選び直す（選択の解除後などに、表の古い選択で選び直さないため）
            if picked is not None and st.session_state.get("_search_table_done") != (table_key, picked):
                st.session_state["_search_table_done"] = (table_key, picked)
                select_track(catalog.tracks, picked)
                st.toast("基準にする曲を選択しました。ほかの画面でもこの曲を使えます。")
                st.rerun()
    song = selected_track(catalog.tracks)
    st.divider()
    st.subheader("現在選択している曲")
    if song is None:
        st.info("検索結果から曲を選び、表の行をクリックしてください。")
    else:
        st.write(f"**{song['track_name']}**")
        st.write(song["artists"])
        st.caption(f"アルバム：{song['album_name']}　／　ジャンル：{song['genres']}")
        st.caption("出典：" + song["data_sources"])
        if song.get("popularity") is not None:
            st.caption(f"人気度：{song['popularity']:g} / 100")
        if st.button("曲の選択を解除", key="_search_clear"):
            clear_selection()
            st.rerun()
        st.page_link("pages/ジャンル比較.py", label="この曲とジャンルの特徴を比較する", icon=":material/bar_chart:")
