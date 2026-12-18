import streamlit as st

st.set_page_config(
    page_title="おとなり",
    page_icon=":material/music_note:",
    layout="wide",
)

from music_app.studio import skin, sidebar, current
skin()
from music_app.data import catalog_for_page
from music_app.home import render_home


def home():
    render_home(catalog_for_page(), show_title=False)


# 左のメニューの表示名と並び順（使う順に並べる）
pages = [
    st.Page(home, title="ホーム", icon=":material/home:", default=True),
    st.Page("pages/曲の検索・選択.py", title="曲の検索・選択", icon=":material/search:"),
    st.Page("pages/似ている楽曲.py", title="似ている楽曲", icon=":material/headphones:"),
    st.Page("pages/似ている曲の人気度.py", title="似ている曲との人気度比較", icon=":material/compare_arrows:"),
    st.Page("pages/ジャンル比較.py", title="ジャンル比較", icon=":material/bar_chart:"),
    st.Page("pages/グループ分け.py", title="グループ分け", icon=":material/scatter_plot:"),
    st.Page("pages/検索履歴.py", title="検索履歴", icon=":material/history:"),
    # 人気度との関係はホームの「このアプリの根拠」から開く詳細ページなので、左のメニューには出さない
    st.Page("pages/人気度との関係.py", title="人気度との関係", icon=":material/insights:"),
    # 「調べたい曲がなかった場合は」（サイドバー）と検索で見つからないときのボタンから開く
    st.Page("pages/曲を追加する.py", title="曲を追加する", icon=":material/library_add:"),
]
page = st.navigation(pages, position="hidden")
slot = sidebar(pages)
try:
    with st.container(key="pagebody"):
        page.run()
finally:
    current(slot)
