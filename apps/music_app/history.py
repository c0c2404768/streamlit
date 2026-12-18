"""小林担当：検索した言葉と、選んだ曲の履歴（サイトを開いている間だけ残る）。"""
from datetime import datetime

import streamlit as st
from music_app.tip import tip

KEY = "search_history"
LIMIT = 50


def _entries(state=None) -> list[dict]:
    state = st.session_state if state is None else state
    return state.setdefault(KEY, [])


def record_search(query: str, state=None):
    """検索した言葉を記録する。前に同じ言葉があれば、新しい位置に移す。"""
    query = (query or "").strip()
    if not query:
        return
    rows = [r for r in _entries(state) if not (r["kind"] == "search" and r["text"] == query)]
    rows.append({"kind": "search", "text": query, "time": datetime.now().strftime("%H:%M")})
    (st.session_state if state is None else state)[KEY] = rows[-LIMIT:]


def record_pick(track_id: str, name: str, artists: str, state=None):
    """選んだ曲を記録する。前に同じ曲があれば、新しい位置に移す。"""
    rows = [r for r in _entries(state) if not (r["kind"] == "pick" and r["track_id"] == str(track_id))]
    rows.append({"kind": "pick", "track_id": str(track_id), "text": str(name), "artists": str(artists),
                 "time": datetime.now().strftime("%H:%M")})
    (st.session_state if state is None else state)[KEY] = rows[-LIMIT:]


def searches(state=None) -> list[dict]:
    """検索した言葉（新しい順）。"""
    return [r for r in reversed(_entries(state)) if r["kind"] == "search"]


def picks(state=None) -> list[dict]:
    """選んだ曲（新しい順）。"""
    return [r for r in reversed(_entries(state)) if r["kind"] == "pick"]


def clear(state=None):
    (st.session_state if state is None else state)[KEY] = []


def render_history(catalog):
    """「検索履歴」ページ。もう一度検索する／もう一度選ぶボタンつき。"""
    from music_app.selection import select_track

    title, note = st.columns([2, 3], vertical_alignment="bottom")
    title.title("検索履歴")
    note.html('<div style="text-align:right;font-size:.75rem;color:#b1b5bf;line-height:1.4;white-space:normal">'
              "※ ページを再読み込みすると、履歴は消えます</div>")
    tip("検索した言葉と、選んだ曲の記録です。押すと、もう一度検索したり、その曲を選び直したりできます。")
    words, songs = searches(), picks()
    if not words and not songs:
        st.info("まだ履歴がありません。「曲の検索・選択」で検索したり、曲を選んだりすると、ここに残ります。")
        st.page_link("pages/曲の検索・選択.py", label="曲を検索して選ぶ", icon=":material/search:")
        return

    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("検索した言葉")
        if not words:
            st.caption("まだありません。")
        for number, row in enumerate(words):
            with st.container(border=True, key=f"_history_word_{number}"):
                text, button = st.columns([3, 2], vertical_alignment="center")
                text.markdown(f"**{row['text']}**  \n:gray[{row['time']}]")
                if button.button("もう一度検索", key=f"_history_search_{number}", icon=":material/search:", width="stretch"):
                    st.session_state.update({"_search_query": row["text"], "_search_genre": "__all__",
                                             "search_genre": "__all__", "_search_region": "all", "_search_page": 1,
                                             "_search_only_added": False})
                    st.switch_page("pages/曲の検索・選択.py")
    with right:
        st.subheader("選んだ曲")
        if not songs:
            st.caption("まだありません。")
        from music_app.artwork import artwork, tile, byline
        images = artwork([song["track_id"] for song in songs[:10]])
        if songs:
            st.html(byline())
        for number, row in enumerate(songs):
            with st.container(border=True, key=f"_history_song_{number}"):
                text, button = st.columns([3, 2], vertical_alignment="center")
                text.markdown(tile(dict(row, track_name=row["text"]), images), unsafe_allow_html=True)
                text.caption(row["time"])
                exists = catalog.tracks.track_id.eq(row["track_id"]).any()
                if button.button("この曲を選ぶ", key=f"_history_pick_{number}", icon=":material/check:", width="stretch",
                                 disabled=not exists, help=None if exists else "追加した曲は、サイトを開き直すと消えています"):
                    select_track(catalog.tracks, row["track_id"])
                    st.switch_page("pages/似ている楽曲.py")
    st.divider()
    if st.button("履歴をすべて消す", key="_history_clear", icon=":material/delete:"):
        clear()
        st.rerun()
