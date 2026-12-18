"""小林担当：検索した言葉と、選んだ曲の履歴（サイトを開いている間だけ残る）。"""
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st
from music_app.tip import tip

KEY = "search_history"
LIMIT = 50
PAGE_SIZE = 10  # 1ページに出す行数


def _now() -> str:
    """サーバーの設定にかかわらず、日本時間で「時:分」を返す。"""
    return datetime.now(ZoneInfo("Asia/Tokyo")).strftime("%H:%M")


def _entries(state=None) -> list[dict]:
    state = st.session_state if state is None else state
    return state.setdefault(KEY, [])


def record_search(query: str, state=None):
    """検索した言葉を記録する。前に同じ言葉があれば、新しい位置に移す。"""
    query = (query or "").strip()
    if not query:
        return
    rows = [r for r in _entries(state) if not (r["kind"] == "search" and r["text"] == query)]
    rows.append({"kind": "search", "text": query, "time": _now()})
    (st.session_state if state is None else state)[KEY] = rows[-LIMIT:]


def record_pick(track_id: str, name: str, artists: str, state=None):
    """選んだ曲を記録する。前に同じ曲があれば、新しい位置に移す。"""
    rows = [r for r in _entries(state) if not (r["kind"] == "pick" and r["track_id"] == str(track_id))]
    rows.append({"kind": "pick", "track_id": str(track_id), "text": str(name), "artists": str(artists),
                 "time": _now()})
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

    rows = max(len(words), len(songs))
    pages = (rows + PAGE_SIZE - 1) // PAGE_SIZE
    page = min(max(st.session_state.get("_history_page", 1), 1), pages)
    first = (page - 1) * PAGE_SIZE
    shown = range(first, min(first + PAGE_SIZE, rows))

    # 左右の高さをそろえるため、1行ずつ「言葉」と「曲」を横に並べる
    st.html('<style>[class*="st-key-_history_word_"],[class*="st-key-_history_song_"]{min-height:104px;display:flex;flex-direction:column;justify-content:center}</style>')
    from music_app.artwork import artwork, tile, byline
    images = artwork([songs[i]["track_id"] for i in shown if i < len(songs)])
    head_left, head_right = st.columns(2, gap="large")
    head_left.subheader("検索した言葉")
    head_right.subheader("選んだ曲")
    if songs:
        head_right.html(byline())
    for number in shown:
        left, right = st.columns(2, gap="large")
        with left:
            if number < len(words):
                row = words[number]
                with st.container(border=True, key=f"_history_word_{number}"):
                    text, button = st.columns([3, 2], vertical_alignment="center")
                    text.markdown(f"**{row['text']}**  \n:gray[{row['time']}]")
                    if button.button("もう一度検索", key=f"_history_search_{number}", icon=":material/search:", width="stretch"):
                        st.session_state.update({"_search_query": row["text"], "_search_genre": "__all__",
                                                 "search_genre": "__all__", "_search_region": "all", "_search_page": 1,
                                                 "_search_only_added": False})
                        st.switch_page("pages/曲の検索・選択.py")
            elif number == 0:
                st.caption("まだありません。")
        with right:
            if number < len(songs):
                row = songs[number]
                with st.container(border=True, key=f"_history_song_{number}"):
                    text, button = st.columns([3, 2], vertical_alignment="center")
                    text.markdown(tile(dict(row, track_name=row["text"]), images), unsafe_allow_html=True)
                    text.caption(row["time"])
                    exists = catalog.tracks.track_id.eq(row["track_id"]).any()
                    if button.button("この曲を選ぶ", key=f"_history_pick_{number}", icon=":material/check:", width="stretch",
                                     disabled=not exists, help=None if exists else "追加した曲は、サイトを開き直すと消えています"):
                        select_track(catalog.tracks, row["track_id"])
                        st.switch_page("pages/似ている楽曲.py")
            elif number == 0:
                st.caption("まだありません。")
    if pages > 1:
        prev_col, label_col, next_col = st.columns([1, 2, 1], vertical_alignment="center")
        if prev_col.button("前の10件", key="_history_prev", icon=":material/chevron_left:", disabled=page <= 1, width="stretch"):
            st.session_state["_history_page"] = page - 1
            st.rerun()
        label_col.markdown(f"<div style='text-align:center'>{page} / {pages} ページ</div>", unsafe_allow_html=True)
        if next_col.button("次の10件", key="_history_next", icon=":material/chevron_right:", icon_position="right",
                           disabled=page >= pages, width="stretch"):
            st.session_state["_history_page"] = page + 1
            st.rerun()
    st.divider()
    if st.button("履歴をすべて消す", key="_history_clear", icon=":material/delete:"):
        clear()
        st.rerun()
