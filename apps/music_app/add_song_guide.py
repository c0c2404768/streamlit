"""小林担当：「調べたい曲がなかった場合は」のやり方を、図つきで説明するページ。

図は Tunebat の画面をそのまま写したものではなく、操作の流れが分かるように簡単にしたイメージ。
"""
import base64

import streamlit as st
from music_app.tip import tip

from music_app.data import catalog_for_page
from music_app.paste import STATE_KEY, TUNEBAT_URL, added_tracks_json, load_added_tracks, render_paste_box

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
    """Ctrl+A でページ全体を選ぶ図（どこからどこまで選ぶか迷わないように、ドラッグは使わない）。"""
    metrics = [("87", "BPM"), ("4:16", "Duration"), ("83", "Popularity"), ("47", "Energy"), ("52", "Danceability"),
               ("29", "Happiness")]
    body = (f"<rect x='12' y='46' width='616' height='262' rx='4' fill='{SELECT}' opacity='0.75'/>"
            f"<rect x='24' y='54' width='592' height='16' rx='3' fill='{PAPER}' opacity='0.55'/>"
            f"<text x='34' y='66' font-size='10' fill='{SUB}'>Key &amp; BPM Finder　Vocal Remover　Song Mastering　…</text>"
            f"<text x='34' y='92' font-size='13' fill='{SUB}'>Kenshi Yonezu</text>"
            f"<text x='34' y='118' font-size='22' font-weight='700' fill='{INK}'>Lemon</text>")
    for i, (value, label) in enumerate(metrics):
        x, y = 34 + (i % 3) * 138, 130 + (i // 3) * 52
        body += (f"<rect x='{x}' y='{y}' width='128' height='44' rx='6' fill='{PAPER}' opacity='0.9'/>"
                 f"<text x='{x + 64}' y='{y + 20}' font-size='16' font-weight='700' fill='{INK}' text-anchor='middle'>{value}</text>"
                 f"<text x='{x + 64}' y='{y + 36}' font-size='10' fill='{SUB}' text-anchor='middle'>{label}</text>")
    body += (f"<text x='34' y='252' font-size='11' fill='{SUB}'>Harmonic Mixing Recommendations</text>"
             f"<rect x='34' y='260' width='400' height='18' rx='3' fill='{PAPER}' opacity='0.6'/>"
             f"<rect x='34' y='282' width='400' height='18' rx='3' fill='{PAPER}' opacity='0.6'/>"
             # キーの絵：Ctrl + A
             f"<rect x='462' y='140' width='150' height='118' rx='12' fill='{PAPER}' stroke='{ACCENT}' stroke-width='3'/>"
             f"<rect x='478' y='170' width='56' height='44' rx='7' fill='{INK}'/>"
             f"<text x='506' y='198' font-size='16' font-weight='700' fill='{PAPER}' text-anchor='middle'>Ctrl</text>"
             f"<text x='545' y='199' font-size='18' font-weight='700' fill='{INK}' text-anchor='middle'>+</text>"
             f"<rect x='556' y='170' width='44' height='44' rx='7' fill='{INK}'/>"
             f"<text x='578' y='199' font-size='18' font-weight='700' fill='{PAPER}' text-anchor='middle'>A</text>"
             f"<text x='537' y='240' font-size='12' fill='{SUB}' text-anchor='middle'>Mac は ⌘ + A</text>"
             f"<text x='537' y='160' font-size='12' font-weight='700' fill='{ACCENT}' text-anchor='middle'>同時に押す</text>"
             f"<text x='34' y='338' font-size='15' fill='{ACCENT}' font-weight='700'>"
             "③ 曲のページを開いたら、Ctrl+A（Mac は ⌘+A）でページ全体を選ぶ</text>"
             f"<text x='34' y='362' font-size='13' fill='{SUB}'>ページ全体が青くなればOK。下のおすすめ曲も選ばれますが、読み取るときに自動で外します</text>")
    return _browser(body, "tunebat.com/Info/Lemon-Kenshi-Yonezu/…", 380)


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
    ("Ctrl+A でページ全体を選ぶ", step_select, "Ctrl+A を押してページ全体を選ぶ図"),
    ("コピーして、このサイトに貼り付ける", step_copy_paste, "Ctrl+C でコピーして Ctrl+V で貼り付ける図"),
    ("確かめて追加する", step_confirm, "読み取った曲を確かめて追加する図"),
]


def render_save_box():
    """追加した曲をファイルに保存し、次に使うときに読み込む（ページを再読み込みしても消えないように）。"""
    st.subheader("追加した曲を保存・読み込む")
    rows = st.session_state.get(STATE_KEY, [])
    if rows:
        st.download_button(f"追加した{len(rows)}曲を保存する", added_tracks_json(rows), file_name="added_tracks.json",
                           mime="application/json", icon=":material/download:", key="_added_save")
    else:
        st.caption("まだ追加した曲はありません。曲を追加すると、ここから保存できます。")
    version = st.session_state.get("_added_load_version", 0)
    uploaded = st.file_uploader("保存した追加曲のファイルを読み込む", type=["json"], key=f"_added_load_{version}")
    if uploaded is not None:
        try:
            loaded = load_added_tracks(uploaded.getvalue())
        except ValueError as error:
            st.error(str(error))
        else:
            known = {row["track_id"] for row in rows}
            st.session_state[STATE_KEY] = [*rows, *[r for r in loaded if r["track_id"] not in known]]
            st.session_state["_added_load_version"] = version + 1
            st.session_state["_added_loaded"] = len(loaded)
            st.rerun()
    if st.session_state.get("_added_loaded"):
        st.success(f"{st.session_state.pop('_added_loaded')}曲を読み込みました。")


def render_add_song():
    catalog = catalog_for_page()
    st.title("調べたい曲がなかった場合は")
    tip("このサイトのデータにない曲は、Tunebat（曲のテンポや明るさなどを調べられるサイト）の曲ページを"
               "コピーして貼り付けると、追加して調べられます。")
    st.link_button("Tunebat を開く", TUNEBAT_URL, icon=":material/open_in_new:", type="primary")

    st.subheader("やり方")
    for number, (title, draw, alt) in enumerate(STEPS, start=1):
        with st.container(border=True):
            st.markdown(f"**{number}. {title}**")
            st.html(picture(draw(), alt))
    tip("図は操作の流れを分かりやすくしたイメージです。実際の Tunebat の画面とは見た目が少し違います。")

    st.subheader("ここに貼り付ける")
    render_paste_box(catalog, key="_page_paste")

    render_save_box()

    with st.expander("うまくいかないとき"):
        st.markdown(
            "- **「曲の情報が見つかりませんでした」と出る**：検索結果の一覧ではなく、曲をクリックして開いた「曲のページ」をコピーしてください。"
            "ブラウザの自動翻訳がオンだと項目名が変わるので、オフにしてからコピーしてください。\n"
            "- **「次の項目が読み取れませんでした」と出る**：選んだ範囲が足りません。ページの中を一度クリックしてから Ctrl+A（Mac は ⌘+A）を押し、ページ全体を選んでコピーしてください。\n"
            "- **Tunebat で「ロボットではありません」と出る**：チェックを入れると曲のページに進めます。\n"
            "- **数値がすべて 0 の曲**：Tunebat に解析データがないため追加できません。\n"
            "- 追加した曲は、サイトを開いている間だけ使えます。再読み込みすると消えるので、残したいときは上の「追加した曲を保存・読み込む」で保存してください。")
