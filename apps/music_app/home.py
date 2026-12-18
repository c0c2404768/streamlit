"""アプリ全体の入口（トップページ）。使い方、各ページへの移動、データの概要を表示する。"""
import numpy as np
import pandas as pd
import streamlit as st

from music_app.data import Catalog
from music_app.popularity import strength_summary

SEARCH = "pages/曲の検索・選択.py"
SIMILAR = "pages/似ている楽曲.py"
ANALYSES = (
    ("pages/ジャンル比較.py", "ジャンル比較", ":material/bar_chart:", "ジャンルごとに、テンポや明るさなどの特徴の分布を比べる"),
    ("pages/グループ分け.py", "グループ分け", ":material/scatter_plot:", "音の特徴が近い曲どうしを、いくつかのグループに分ける"),
    ("pages/人気度との関係.py", "人気度との関係", ":material/insights:", "音の特徴やジャンルと人気度の関係の強さを調べる"),
)


def _text(value, empty="—") -> str:
    return empty if value is None or (isinstance(value, float) and pd.isna(value)) or value is pd.NA else str(value)


def search_button(label: str, key: str, primary: bool = True):
    """曲の検索画面へ移動するボタン。文字だけのリンクより目立たせる。"""
    if st.button(label, key=key, icon=":material/search:", type="primary" if primary else "secondary", width="stretch"):
        st.switch_page(SEARCH)


def render_basis(catalog: Catalog):
    """人気度との関係ページの結果を短くまとめ、「人気度を使わずに探す」根拠として示す。"""
    st.subheader("このアプリの根拠：なぜ人気度を使わないのか")
    tracks = catalog.tracks
    if "popularity" not in tracks or tracks["popularity"].notna().sum() < 3:
        st.caption("このデータには人気度がないため、根拠の数値は表示できません。")
        return
    summary = strength_summary(tracks, catalog.genre_rows)
    with st.container(border=True):
        st.write("音の特徴やジャンルから、曲の人気度をどれくらい説明できるかを調べました。"
                 "数値は0〜1で、1に近いほど関係が強いことを表します。")
        items = (("音の特徴4つ", "core", "テンポ・力強さ・明るさ・ノリの良さから人気度を予測したときの重相関係数"),
                 ("音の特徴14項目", "all", "Spotifyの14項目すべてから人気度を予測したときの重相関係数"),
                 ("ジャンル", "genre", "ジャンルごとの平均人気度の違いから求めた相関比"))
        for column, (title, key, help_text) in zip(st.columns(3), items):
            value = summary[key]
            column.metric(title, "—" if np.isnan(value) else f"{value:.2f}", help=help_text)
            if not np.isnan(value):
                column.caption(f"人気度のばらつきの {value ** 2 * 100:.0f}% を説明")
        st.markdown("**音の特徴と人気度の関係はとても弱い**ことが分かりました。"
                    "人気度で絞ると、音は好みに近いのに人気が低いだけの曲を見落としてしまいます。"
                    "そのため、このアプリは**音の特徴だけ**で似ている曲を探し、人気度は好みで絞り込む条件にとどめています。")
        st.page_link("pages/人気度との関係.py", label="詳しい分析を見る（人気度との関係）", icon=":material/insights:")


def render_home(catalog: Catalog, show_title: bool = True):
    from music_app.studio import launch
    launch(catalog)
    with st.expander("音の特徴と人気度について"):
        render_basis(catalog)
    with st.expander("収録データと出典"):
        report = catalog.report
        c1, c2, c3 = st.columns(3)
        c1.metric("曲の数", f"{report.get('楽曲数', len(catalog.tracks)):,}")
        c2.metric("ジャンルの数", f"{report.get('ジャンル数', 0):,}")
        c3.metric("ジャンル集計用の行数", f"{report.get('ジャンル集計用の行数', len(catalog.genre_rows)):,}")
        st.caption("主な出典：[Spotify Tracks Dataset](https://huggingface.co/datasets/maharshipandya/spotify-tracks-dataset)"
                   "（Hugging Face、BSDライセンス）。左の「調べたい曲がなかった場合は」から、曲の追加や別のCSVの読み込みもできます。")
        st.caption("東京工科大学 社会情報プロジェクト実習II　G1（入江 諒・長島 清華・小林 琉永・及川 拓海）")
