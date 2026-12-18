from base64 import b64encode
from html import escape

import streamlit as st
from music_app.artwork import artwork, tile, byline
from music_app.selection import select_track
from music_app.history import record_pick, record_search, _entries as history_entries
from music_app.recommend import recommend, reason
from music_app.genre_covers import cover_key, genre_css, genre_title, genre_order

SEARCH = "pages/曲の検索・選択.py"
SIMILAR = "pages/似ている楽曲.py"


def waves():
    curves = "".join(
        f'<path d="M-10 {120+i*2} C110 {80+i*4} 120 {-50+i*6} 240 {90+i*2} '
        f'S390 {300-i*8} 460 {103-i*2} S600 {65+i*7} 710 {38+i*2}"/>'
        for i in range(42))
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 680 250" preserveAspectRatio="none">'
            '<defs><linearGradient id="tone"><stop stop-color="#49f2ba" stop-opacity="0"/>'
            '<stop offset=".32" stop-color="#49f2ba"/><stop offset=".74" stop-color="#9ca8ff"/>'
            '<stop offset="1" stop-color="#efa0ff"/></linearGradient></defs>'
            f'<g stroke="url(#tone)" stroke-width="1.45" fill="none">{curves}</g></svg>')


def recommendations(catalog):
    """おすすめ曲（検索履歴が変わったときだけ計算し直す）。"""
    entries = history_entries()
    signature = (len(catalog.tracks), tuple((r["kind"], r.get("track_id"), r["text"]) for r in entries[-8:]))
    saved = st.session_state.get("_home_recommend")
    if not saved or saved[0] != signature:
        songs, personal = recommend(catalog.tracks, entries)
        saved = (signature, songs[["track_id", "track_name", "artists"]].reset_index(drop=True), personal)
        st.session_state["_home_recommend"] = saved
    return saved[1], saved[2]


def launch(catalog):
    with st.container(key="hero"):
        art = b64encode(waves().encode()).decode()
        st.html(f'<style>.st-key-hero::before{{content:"";position:absolute;inset:0 0 0 49%;background:url(data:image/svg+xml;base64,{art}) center/100% 100% no-repeat;z-index:-1;pointer-events:none}}</style>')
        st.title("好きな曲の、となりへ。")
        st.write("テンポや明るさが近い曲を、好きな一曲から。")
        with st.form("find", border=False, clear_on_submit=True):
            field, submit = st.columns([4,1], vertical_alignment="center", gap="small")
            query = field.text_input("曲名・アーティスト", placeholder="曲名・アーティストで検索",
                                     icon=":material/search:", label_visibility="collapsed")
            if submit.form_submit_button("検索", type="primary", key="_home_step_search", width="stretch"):
                record_search(query)
                st.session_state.update(_search_query=query.strip(), _search_genre="__all__",
                                        _search_region="all", _search_page=1, _search_only_added=False)
                st.switch_page(SEARCH)
    selected = st.session_state.get("selected_track")
    if selected:
        with st.container(key="active"):
            info, more = st.columns([3, 2], vertical_alignment="center")
            info.html(tile(selected, artwork([selected["track_id"]])))
            more.page_link(SIMILAR, label="似ている楽曲を見る", icon=":material/headphones:")
    songs, personal = recommendations(catalog)
    if not songs.empty:
        title = "あなたへのおすすめ" if personal else "人気の曲から探す"
        hint = ""
        if personal:
            note = escape(f"「{reason(history_entries())}」など、最近の検索履歴から選んでいます。横にスクロールすると{len(songs)}曲見られます。", quote=True)
            hint = (f' <span title="{note}" style="display:inline-flex;align-items:center;justify-content:center;'
                    'width:18px;height:18px;margin-left:8px;border-radius:50%;border:1px solid currentColor;'
                    'font-size:12px;opacity:.6;cursor:help;vertical-align:middle">?</span>')
        st.html(f'<div class="section-title"><span>{title}{hint}</span>{byline()}</div>')
        images = artwork(songs.track_id)
        with st.container(key="albums"):
            for rank, (column, (_, song)) in enumerate(zip(st.columns(len(songs)), songs.iterrows()), 1):
                with column:
                    st.html(tile(song, images, big=True))
                    if st.button("似た曲を探す", icon=":material/arrow_forward:", icon_position="right",
                                 key=f"hitgo{rank}", width="stretch"):
                        select_track(catalog.tracks, song.track_id)
                        record_pick(song.track_id, song.track_name, song.artists)
                        st.switch_page(SIMILAR)
    genres = genre_order(catalog.genre_rows.track_genre.dropna().unique())
    if genres:
        st.html(f'<style>{genre_css(genres)}</style><div class="section-title">ジャンルから探す</div>')
        with st.container(key="covers"):
            for col, genre in zip(st.columns(len(genres)), genres):
                if col.button(genre_title(genre), key=cover_key(genre), width="stretch"):
                    st.session_state.update(pending_search_genre=genre, _search_region="all")
                    st.switch_page(SEARCH)
