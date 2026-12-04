"""小林担当：「調べたい曲がなかった場合は」のやり方を、図つきで説明するページ。

図は Tunebat の画面をそのまま写したものではなく、操作の流れが分かるように簡単にしたイメージ。
"""
import base64

import streamlit as st

from music_app.data import catalog_for_page
from music_app.paste import TUNEBAT_URL, render_paste_box

MAIN, ACCENT, INK, SUB, LINE, PAPER = "#2E7D6B", "#C55A11", "#1F2A27", "#6B7772", "#D3DDD8", "#FFFFFF"
SELECT = "#B9D7F5"
FONT = "font-family='Noto Sans JP, Hiragino Sans, Meiryo, sans-serif'"


def _browser(body: str, address: str, height: int = 300) -> str:
    """ブラウザの枠（アドレス欄つき）で中身を囲んだ SVG。"""
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 640 {height}' {FONT}>"
            f"<rect x='1' y='1' width='638' height='{height - 2}' rx='12' fill='{PAPER}' stroke='{LINE}' stroke-width='2'/>"
            f"<rect x='1' y='1' width='638' height='38' rx='12' fill='#EEF3F1'/>"
            f"<rect x='1' y='26' width='638' height='13' fill='#EEF3F1'/>"
            "<circle cx='22' cy='20' r='5' fill='#E0675B'/><circle cx='38' cy='20' r='5' fill='#E9B949'/>"
            "<circle cx='54' cy='20' r='5' fill='#5DBB63'/>"
            f"<rect x='76' y='9' width='480' height='22' rx='11' fill='{PAPER}' stroke='{LINE}'/>"
            f"<text x='92' y='25' font-size='13' fill='{SUB}'>{address}</text>"
            f"{body}</svg>")


def _cursor(x: float, y: float) -> str:
    return (f"<path d='M{x} {y} l0 22 l6 -6 l5 11 l4 -2 l-5 -11 l8 0 z' fill='{INK}' stroke='{PAPER}' stroke-width='1.5'/>")


def _badge(x: float, y: float, text: str, width: int = 96) -> str:
    return (f"<rect x='{x}' y='{y}' width='{width}' height='28' rx='6' fill='{INK}'/>"
            f"<text x='{x + width / 2}' y='{y + 19}' font-size='14' font-weight='700' fill='{PAPER}' text-anchor='middle'>{text}</text>")


def step_search() -> str:
    body = (f"<text x='320' y='96' font-size='26' font-weight='700' fill='{INK}' text-anchor='middle'>Key &amp; BPM Database</text>"
            f"<rect x='70' y='130' width='390' height='46' rx='8' fill='{PAPER}' stroke='{ACCENT}' stroke-width='3'/>"
            f"<text x='90' y='160' font-size='17' fill='{INK}'>Lemon 米津玄師</text>"
            f"<rect x='475' y='130' width='95' height='46' rx='8' fill='#3D6DEB'/>"
            f"<text x='522' y='159' font-size='16' font-weight='700' fill='{PAPER}' text-anchor='middle'>Search</text>"
            + _cursor(552, 168) +
            f"<text x='70' y='214' font-size='15' fill='{ACCENT}' font-weight='700'>① 曲名やアーティスト名を入れて「Search」</text>"
            f"<text x='70' y='240' font-size='13' fill='{SUB}'>英語・ローマ字の方が見つかりやすいことがあります（例：Lemon Kenshi Yonezu）</text>")
    return _browser(body, "tunebat.com", 270)


def step_open() -> str:
    rows = [("Kenshi Yonezu", "Lemon", True), ("Kenshi Yonezu", "Lemon - Live", False), ("Jam'addict", "Lemon", False)]
    body = f"<text x='40' y='74' font-size='15' font-weight='700' fill='{INK}'>検索結果</text>"
    for i, (artist, title, hit) in enumerate(rows):
        y = 88 + i * 58
        body += (f"<rect x='40' y='{y}' width='560' height='48' rx='8' fill='{'#FFF4EC' if hit else PAPER}' "
                 f"stroke='{ACCENT if hit else LINE}' stroke-width='{3 if hit else 1}'/>"
                 f"<rect x='52' y='{y + 8}' width='32' height='32' rx='4' fill='#D9E4E0'/>"
                 f"<text x='96' y='{y + 20}' font-size='12' fill='{SUB}'>{artist}</text>"
                 f"<text x='96' y='{y + 38}' font-size='15' font-weight='700' fill='{INK}'>{title}</text>"
                 f"<text x='420' y='{y + 30}' font-size='13' fill='{SUB}'>B major ・ 87 BPM</text>")
    body += _cursor(250, 112) + (f"<text x='40' y='270' font-size='15' fill='{ACCENT}' font-weight='700'>"
                                 "② 調べたい曲をクリックして、曲のページを開く</text>")
    return _browser(body, "tunebat.com/Search?q=…", 290)


def step_select() -> str:
    metrics = [("87", "BPM"), ("4:16", "Duration"), ("83", "Popularity"), ("47", "Energy"), ("52", "Danceability"),
               ("29", "Happiness")]
    body = (f"<rect x='34' y='56' width='572' height='196' rx='4' fill='{SELECT}' opacity='0.75'/>"
            f"<text x='58' y='80' font-size='13' fill='{SUB}'>Kenshi Yonezu</text>"
            f"<text x='58' y='106' font-size='22' font-weight='700' fill='{INK}'>Lemon</text>")
    for i, (value, label) in enumerate(metrics):
        x, y = 44 + (i % 3) * 190, 126 + (i // 3) * 58
        body += (f"<rect x='{x}' y='{y}' width='176' height='48' rx='6' fill='{PAPER}' opacity='0.9'/>"
                 f"<text x='{x + 88}' y='{y + 22}' font-size='17' font-weight='700' fill='{INK}' text-anchor='middle'>{value}</text>"
                 f"<text x='{x + 88}' y='{y + 40}' font-size='11' fill='{SUB}' text-anchor='middle'>{label}</text>")
    body += (f"<text x='44' y='278' font-size='12' fill='{SUB}'>… Loudness まで選ぶ</text>"
             f"<circle cx='40' cy='62' r='6' fill='{ACCENT}'/>" + _cursor(40, 62) +
             f"<path d='M60 80 C 240 150, 420 190, 590 240' fill='none' stroke='{ACCENT}' stroke-width='3' stroke-dasharray='8 6'/>"
             f"<path d='M590 240 l-14 -2 l8 -10 z' fill='{ACCENT}'/>" + _cursor(596, 246) +
             f"<text x='34' y='310' font-size='15' fill='{ACCENT}' font-weight='700'>"
             "③ 曲名の少し上から、マウスを押したまま下へドラッグして選ぶ</text>"
             f"<text x='34' y='334' font-size='13' fill='{SUB}'>難しいときは Ctrl+A（Mac は ⌘+A）でページ全体を選んでもOKです</text>")
    return _browser(body, "tunebat.com/Info/Lemon-Kenshi-Yonezu/…", 352)


def step_copy_paste() -> str:
    body = (f"<rect x='34' y='60' width='250' height='150' rx='8' fill='{SELECT}' opacity='0.75'/>"
            f"<text x='50' y='86' font-size='13' fill='{SUB}'>Kenshi Yonezu</text>"
            f"<text x='50' y='110' font-size='18' font-weight='700' fill='{INK}'>Lemon</text>"
            f"<text x='50' y='136' font-size='12' fill='{SUB}'>87 BPM ・ 83 Popularity …</text>"
            + _badge(50, 160, "Ctrl+C", 90) +
            f"<text x='150' y='179' font-size='12' fill='{SUB}'>でコピー</text>"
            f"<path d='M300 135 L 340 135' stroke='{ACCENT}' stroke-width='4'/><path d='M346 135 l-12 -8 l0 16 z' fill='{ACCENT}'/>"
            f"<rect x='360' y='52' width='250' height='230' rx='10' fill='#EEF3F1' stroke='{LINE}'/>"
            f"<text x='376' y='78' font-size='13' font-weight='700' fill='{INK}'>調べたい曲がなかった場合は</text>"
            f"<rect x='376' y='92' width='218' height='70' rx='6' fill='{PAPER}' stroke='{ACCENT}' stroke-width='3'/>"
            f"<text x='388' y='116' font-size='12' fill='{SUB}'>Kenshi Yonezu</text>"
            f"<text x='388' y='134' font-size='12' fill='{SUB}'>Lemon …</text>"
            + _badge(376, 172, "Ctrl+V", 90) +
            f"<text x='476' y='191' font-size='12' fill='{SUB}'>で貼り付け</text>"
            f"<rect x='376' y='212' width='218' height='32' rx='8' fill='{MAIN}'/>"
            f"<text x='485' y='233' font-size='14' font-weight='700' fill='{PAPER}' text-anchor='middle'>読み取る</text>"
            + _cursor(566, 234) +
            f"<text x='34' y='308' font-size='15' fill='{ACCENT}' font-weight='700'>"
            "④ Ctrl+C でコピー → このサイトの欄に Ctrl+V で貼り付け →「読み取る」</text>"
            f"<text x='34' y='332' font-size='13' fill='{SUB}'>Mac は ⌘+C・⌘+V。右クリックの「コピー」「貼り付け」でもできます</text>")
    return _browser(body, "このサイト", 350)


def step_confirm() -> str:
    body = (f"<rect x='150' y='58' width='340' height='200' rx='10' fill='{PAPER}' stroke='{LINE}' stroke-width='2'/>"
            f"<text x='170' y='84' font-size='14' font-weight='700' fill='{INK}'>読み取った曲</text>"
            f"<text x='170' y='108' font-size='11' fill='{SUB}'>曲名</text>"
            f"<rect x='170' y='114' width='300' height='26' rx='5' fill='#F3F8F6' stroke='{LINE}'/>"
            f"<text x='180' y='132' font-size='13' fill='{INK}'>Lemon</text>"
            f"<text x='170' y='156' font-size='11' fill='{SUB}'>アーティスト</text>"
            f"<rect x='170' y='162' width='300' height='26' rx='5' fill='#F3F8F6' stroke='{LINE}'/>"
            f"<text x='180' y='180' font-size='13' fill='{INK}'>米津玄師</text>"
            f"<rect x='170' y='204' width='300' height='36' rx='8' fill='{MAIN}'/>"
            f"<text x='320' y='227' font-size='14' font-weight='700' fill='{PAPER}' text-anchor='middle'>この曲を追加して選ぶ</text>"
            + _cursor(448, 230) +
            f"<text x='34' y='292' font-size='15' fill='{ACCENT}' font-weight='700'>"
            "⑤ 曲名とアーティストを確かめて「この曲を追加して選ぶ」</text>"
            f"<text x='34' y='316' font-size='13' fill='{SUB}'>選んだ曲は「似ている楽曲」や「似ている曲との人気度比較」でそのまま使えます</text>")
    return _browser(body, "このサイト", 334)


def picture(svg: str, alt: str) -> str:
    data = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f'<img src="data:image/svg+xml;base64,{data}" alt="{alt}" style="width:100%;max-width:640px;height:auto">'


STEPS = [
    ("Tunebat で曲を探す", step_search, "Tunebat のトップページで曲名を検索する図"),
    ("曲のページを開く", step_open, "検索結果から曲をクリックする図"),
    ("曲名から下をドラッグして選ぶ", step_select, "曲名から Loudness までをドラッグして選ぶ図"),
    ("コピーして、このサイトに貼り付ける", step_copy_paste, "Ctrl+C でコピーして Ctrl+V で貼り付ける図"),
    ("確かめて追加する", step_confirm, "読み取った曲を確かめて追加する図"),
]


def render_add_song():
    catalog = catalog_for_page()
    st.title("調べたい曲がなかった場合は")
    st.caption("このサイトのデータにない曲は、Tunebat（曲のテンポや明るさなどを調べられるサイト）の曲ページを"
               "コピーして貼り付けると、追加して調べられます。")
    st.link_button("Tunebat を開く", TUNEBAT_URL, icon=":material/open_in_new:", type="primary")

    st.subheader("やり方")
    for number, (title, draw, alt) in enumerate(STEPS, start=1):
        with st.container(border=True):
            st.markdown(f"**{number}. {title}**")
            st.html(picture(draw(), alt))
    st.caption("図は操作の流れを分かりやすくしたイメージです。実際の Tunebat の画面とは見た目が少し違います。")

    st.subheader("ここに貼り付ける")
    render_paste_box(catalog, key="_page_paste")

    with st.expander("うまくいかないとき"):
        st.markdown(
            "- **「曲の情報が見つかりませんでした」と出る**：検索結果の一覧ではなく、曲をクリックして開いた「曲のページ」をコピーしてください。"
            "ブラウザの自動翻訳がオンだと項目名が変わるので、オフにしてからコピーしてください。\n"
            "- **「次の項目が読み取れませんでした」と出る**：選んだ範囲が足りません。曲名から Loudness まで入るように選ぶか、Ctrl+A で全体を選んでください。\n"
            "- **Tunebat で「ロボットではありません」と出る**：チェックを入れると曲のページに進めます。\n"
            "- **数値がすべて 0 の曲**：Tunebat に解析データがないため追加できません。\n"
            "- 追加した曲は、このブラウザでサイトを開いている間だけ使えます。ページを再読み込みすると消えます。")
