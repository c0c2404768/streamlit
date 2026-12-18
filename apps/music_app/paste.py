"""小林担当：Tunebat の曲ページをコピーして貼り付けた文章から、曲の情報を読み取って追加する。

Tunebat の曲ページで Ctrl+A（全選択）してコピーすると、次のような並びの文章になる（値のあとに項目名）。

    Mariah Carey
    All I Want for Christmas Is You
    G Major
    Key
    9B
    Camelot
    150
    BPM
    4:02
    Duration
    Release Date: October 28, 1994
    Album: Merry Christmas
    ...
    91
    Popularity
    63
    Energy
    ...
    -7 dB
    Loudness
    Harmonic Mixing Recommendations   ← ここから下はおすすめ曲の一覧なので読まない

値は Tunebat の0〜100をデータセットと同じ0〜1にそろえる（100で割る）。
"""
from datetime import date
import hashlib
import re

import pandas as pd

from music_app.data import ADDED_GENRE_SOURCES, FILLED_FROM_ARTIST, Catalog, apply_japanese_names, artist_genres, \
    load_artist_genre_table, main_artist, normalize_text, prepare_catalog

TUNEBAT_URL = "https://tunebat.com/"
PASTED_SOURCE = "Tunebat（貼り付け）"
STATE_KEY = "user_added_tracks"
MAX_PASTE_CHARS = 20000  # Tunebat の曲ページは数千文字。これより多いと動作が重くなるので上限を付ける

# 項目名（英語のほか、ブラウザの自動翻訳でよく出る日本語も受け付ける）
LABELS = {
    "key": "key", "キー": "key", "調": "key",
    "camelot": "camelot", "キャメロット": "camelot",
    "bpm": "bpm", "テンポ": "bpm",
    "duration": "duration", "長さ": "duration", "時間": "duration", "期間": "duration", "再生時間": "duration",
    "popularity": "popularity", "人気": "popularity", "人気度": "popularity",
    "energy": "energy", "エネルギー": "energy",
    "danceability": "danceability", "ダンス性": "danceability", "踊りやすさ": "danceability", "ダンサビリティ": "danceability",
    "happiness": "happiness", "幸福": "happiness", "幸福度": "happiness", "幸せ": "happiness",
    "acousticness": "acousticness", "アコースティック性": "acousticness", "アコースティック": "acousticness",
    "instrumentalness": "instrumentalness", "インストゥルメンタル性": "instrumentalness", "器楽性": "instrumentalness",
    "liveness": "liveness", "ライブ性": "liveness", "ライブ感": "liveness",
    "speechiness": "speechiness", "スピーチ性": "speechiness",
    "loudness": "loudness", "ラウドネス": "loudness", "音量": "loudness",
}
STOP_WORDS = ("harmonic mixing recommendations", "other recommendations", "ハーモニックミキシング")
NOTES = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
KEY_PATTERN = re.compile(r"^([A-Ga-g])\s*([♯#♭b]?)\s*(major|minor)$", re.IGNORECASE)
REQUIRED = {"bpm": "BPM", "popularity": "Popularity（人気度）", "energy": "Energy（力強さ）",
            "danceability": "Danceability（ノリの良さ）", "happiness": "Happiness（明るさ）"}
UNIT = {"energy": "energy", "danceability": "danceability", "happiness": "valence", "acousticness": "acousticness",
        "instrumentalness": "instrumentalness", "liveness": "liveness", "speechiness": "speechiness"}


def _number(text: str) -> float | None:
    match = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*(?:db)?", text.strip().lower().replace(",", ""))
    return float(match.group(1)) if match else None


def _key(text: str) -> tuple[int, int] | None:
    """「G Major」「C♯ minor」→（キーの番号, 長調=1・短調=0）。"""
    match = KEY_PATTERN.match(text.strip())
    if not match:
        return None
    note, accidental, scale = match.groups()
    number = NOTES[note.lower()] + (1 if accidental in "♯#" and accidental else -1 if accidental in "♭b" and accidental else 0)
    return number % 12, 1 if scale.lower() == "major" else 0


def spotify_id_from(text: str) -> str | None:
    """Tunebat や Spotify のページのアドレスから、22文字の Spotify 楽曲IDを取り出す。"""
    match = re.search(r"(?:tunebat\.com/Info/[^\s/]*/|open\.spotify\.com/(?:intl-[a-z]+/)?track/)([A-Za-z0-9]{22})", text or "")
    return match.group(1) if match else None


def parse_tunebat_text(text: str, url: str = "") -> dict:
    """貼り付けた文章から1曲分の情報を読み取る。読み取れないときは、理由を書いた ValueError を出す。"""
    lines = [line.strip() for line in str(text or "").replace(" ", " ").splitlines()]
    lines = [line for line in lines if line]
    # おすすめ曲の一覧より下は読まないので、先に切り捨てる（長い文章でも処理が重くならないように）
    stop = next((i for i, line in enumerate(lines) if any(line.lower().startswith(w) for w in STOP_WORDS)), None)
    lines = lines if stop is None else lines[:stop]
    if not lines:
        raise ValueError("貼り付けた文章が空です。Tunebat の曲ページをコピーしてから貼り付けてください。")
    # 最初の「Key」の直前の行がキー、その2行上がアーティスト、1行上が曲名
    start = next((i for i, line in enumerate(lines) if LABELS.get(line.lower()) == "key" and i >= 1 and _key(lines[i - 1])), None)
    if start is None:
        raise ValueError("曲の情報が見つかりませんでした。Tunebat の「曲のページ」（Key・BPM・Popularity などが並ぶページ）"
                         "を開いて、Ctrl+A（Mac は ⌘+A）でページ全体を選んでからコピーしてください。ブラウザの自動翻訳がオンの場合は、オフにしてからコピーしてください。")
    key, mode = _key(lines[start - 1])
    title = lines[start - 2] if start >= 2 else ""
    artist = lines[start - 3] if start >= 3 else ""
    values: dict[str, float | str] = {}
    album = ""
    for i in range(start + 1, len(lines)):
        line = lines[i]
        if any(word in line.lower() for word in STOP_WORDS):
            break
        if line.lower().startswith("album:") and not album:
            album = line.split(":", 1)[1].strip()
        label = LABELS.get(line.lower())
        if label is None or label in values or i == 0:
            continue
        previous = lines[i - 1]
        if label == "camelot":
            values[label] = previous
        elif label == "duration":
            match = re.fullmatch(r"(?:(\d+):)?(\d+):(\d{2})", previous)
            if match:
                hours, minutes, seconds = (int(part or 0) for part in match.groups())
                values[label] = (hours * 3600 + minutes * 60 + seconds) * 1000
        else:
            number = _number(previous)
            if number is not None:
                values[label] = number
    missing = [name for label, name in REQUIRED.items() if label not in values]
    if missing:
        raise ValueError("次の項目が読み取れませんでした：" + "、".join(missing)
                         + "。曲のページで Ctrl+A（Mac は ⌘+A）を押してページ全体を選び、コピーし直してください。")
    for label in ("popularity", *UNIT):
        if label in values and not 0 <= values[label] <= 100:
            raise ValueError(f"{label} の値（{values[label]:g}）が0〜100の範囲にありません。")
    if not values["bpm"] > 0:
        raise ValueError("BPM が0以下です。Tunebat に解析データがない曲は追加できません。")
    if values["energy"] == values["danceability"] == values["happiness"] == 0:
        raise ValueError("Tunebat にこの曲の解析データがないようです（数値がすべて0）。別の曲を選んでください。")
    spotify_id = spotify_id_from(url)
    track_id = spotify_id or "tb-" + hashlib.sha1(normalize_text(f"{artist}|{title}").encode()).hexdigest()[:19]
    row = {
        "track_id": track_id, "artists": ";".join(part.strip() for part in artist.split(", ") if part.strip()) or artist,
        "album_name": album, "track_name": title, "popularity": values["popularity"],
        "duration_ms": values.get("duration"), "key": key, "mode": mode, "loudness": values.get("loudness"),
        "tempo": values["bpm"], "camelot": values.get("camelot", ""),
        "data_sources": PASTED_SOURCE, "retrieved_on": date.today().isoformat(),
        "spotify_url": f"https://open.spotify.com/track/{spotify_id}" if spotify_id else "",
    }
    for label, column in UNIT.items():
        row[column] = values[label] / 100 if label in values else None
    return row


def find_existing(tracks: pd.DataFrame, row: dict) -> str | None:
    """同じ曲がすでにデータにあれば、その曲IDを返す（Spotify ID が同じか、曲名とアーティストが同じ）。"""
    if row["track_id"] in set(tracks.track_id):
        return row["track_id"]
    title, artist = normalize_text(row["track_name"]), main_artist(row["artists"])
    original = tracks["artists_romaji"] if "artists_romaji" in tracks else tracks.artists
    same = tracks._title.eq(title) & (original.map(main_artist).eq(artist) | tracks.artists.map(main_artist).eq(artist))
    return str(tracks.loc[same, "track_id"].iloc[0]) if same.any() else None


def add_user_tracks(catalog: Catalog, rows: list[dict]) -> Catalog:
    """貼り付けで追加した曲を、今のデータの最後に加える（この画面を開いている間だけ）。
    ジャンルは、元データに同じアーティストの曲があればそのジャンル、なければアーティスト表、どちらもなければ未登録。
    ジャンル比較の集計（genre_rows）には加えない。"""
    if not rows:
        return catalog
    extra = apply_japanese_names(prepare_catalog(pd.DataFrame(rows), source_label=PASTED_SOURCE)).tracks
    extra = extra.loc[~extra.track_id.isin(set(catalog.tracks.track_id))].copy()
    if extra.empty:
        return catalog
    original = extra["artists_romaji"] if "artists_romaji" in extra else extra.artists
    main = original.map(main_artist)
    extra["genre_source"] = "未登録"
    lookup = artist_genres(catalog.genre_rows)
    fill = extra.genres.eq("未登録") & main.isin(lookup)
    extra.loc[fill, "genres"] = main[fill].map(lookup)
    extra.loc[fill, "genre_source"] = FILLED_FROM_ARTIST
    table = load_artist_genre_table()
    if table is not None and len(table):
        genre_of, source_of = dict(zip(table._main, table.genre)), dict(zip(table._main, table.genre_source))
        found = extra.genres.eq("未登録") & main.isin(genre_of)
        extra.loc[found, "genres"] = main[found].map(genre_of)
        extra.loc[found, "genre_source"] = main[found].map(source_of).where(
            main[found].map(source_of).isin(ADDED_GENRE_SOURCES), ADDED_GENRE_SOURCES[-1])
    tracks = pd.concat([catalog.tracks, extra], ignore_index=True)
    report = dict(catalog.report)
    report.update({"貼り付けで追加した曲数": len(extra), "楽曲数": len(tracks)})
    return Catalog(catalog.genre_rows, tracks, catalog.features, report)


def added_tracks_json(rows: list[dict]) -> str:
    """追加した曲をファイルに保存するための文章（JSON）。空の値は null にする。"""
    import json

    def clean(value):
        if hasattr(value, "item"):
            value = value.item()
        return None if isinstance(value, float) and value != value else value
    return json.dumps([{key: clean(value) for key, value in row.items()} for row in rows], ensure_ascii=False)


def load_added_tracks(content: bytes | str) -> list[dict]:
    """保存した追加曲のファイルを読み込む。形が違うときは ValueError。"""
    import json
    try:
        rows = json.loads(content)
    except (ValueError, TypeError) as error:
        raise ValueError("追加した曲のファイルを読み込めませんでした。このサイトで保存したファイルを選んでください。") from error
    need = {"track_id", "track_name", "artists", "tempo", "popularity", "energy", "danceability", "valence"}
    if not isinstance(rows, list) or not all(isinstance(r, dict) and need <= set(r) for r in rows):
        raise ValueError("追加した曲のファイルを読み込めませんでした。このサイトで保存したファイルを選んでください。")
    return rows


def _label_value(value, unit="") -> str:
    return "—" if value is None or pd.isna(value) else f"{value:g}{unit}"


def render_paste_box(catalog: Catalog, key: str = "_paste", compact: bool = False):
    """貼り付け欄 → 読み取り → 確認 → 追加。サイドバー（compact）と「曲を追加する」ページで共通に使う。"""
    import streamlit as st
    from music_app.tip import tip
    from music_app.selection import select_track

    done = st.session_state.pop(f"{key}_done", None)
    if done:
        st.success(f"「{done}」を追加して選びました。")
        st.page_link("pages/似ている楽曲.py", label="似ている楽曲を見る", icon=":material/headphones:")
        st.page_link("pages/似ている曲の人気度.py", label="似ている曲との人気度比較", icon=":material/compare_arrows:")
    text = st.text_area("Tunebat の曲ページをコピーして、ここに貼り付け", key=f"{key}_text", height=90 if compact else 160,
                        placeholder="ここをクリックして Ctrl+V（Mac は ⌘+V）で貼り付け", max_chars=MAX_PASTE_CHARS)
    if len(text or "") >= MAX_PASTE_CHARS:
        st.warning(f"貼り付けた文章が長すぎるため、{MAX_PASTE_CHARS:,}文字までで切りました。曲の情報は先頭にあるので、このまま「読み取る」を押してください。")
    if st.button("読み取る", key=f"{key}_read", icon=":material/content_paste_search:", type="primary", width="stretch"):
        st.session_state.pop(f"{key}_error", None)
        st.session_state.pop(f"{key}_row", None)
        try:
            row = parse_tunebat_text(text)
            st.session_state[f"{key}_row"] = row
            st.session_state[f"{key}_title"] = row["track_name"]
            st.session_state[f"{key}_artist"] = row["artists"]
        except ValueError as error:
            st.session_state[f"{key}_error"] = str(error)
    if st.session_state.get(f"{key}_error"):
        st.error(st.session_state[f"{key}_error"])
    row = st.session_state.get(f"{key}_row")
    if row is None:
        return
    with st.container(border=True):
        st.markdown("**読み取った曲**")
        row["track_name"] = st.text_input("曲名", key=f"{key}_title").strip()
        row["artists"] = st.text_input("アーティスト", key=f"{key}_artist").strip()
        numbers = [("BPM", _label_value(row["tempo"])), ("人気度", _label_value(row["popularity"])),
                   ("力強さ", _label_value(row["energy"] * 100)), ("ノリの良さ", _label_value(row["danceability"] * 100)),
                   ("明るさ", _label_value(row["valence"] * 100))]
        st.caption("　".join(f"{name} **{value}**" for name, value in numbers))
        existing = find_existing(catalog.tracks, row)
        if existing is not None:
            st.info("この曲はすでにデータに入っています。")
            if st.button("この曲を選ぶ", key=f"{key}_pick_existing", icon=":material/check:", width="stretch"):
                select_track(catalog.tracks, existing)
                st.session_state.pop(f"{key}_row", None)
                st.toast("曲を選びました。ほかの画面でもこの曲を使えます。")
                st.rerun()
        elif st.button("この曲を追加して選ぶ", key=f"{key}_add", icon=":material/add:", type="primary", width="stretch"):
            if not row["track_name"] or not row["artists"]:
                st.error("曲名とアーティストを入れてください。")
                return
            rows = [*st.session_state.get(STATE_KEY, []), dict(row)]
            added = add_user_tracks(catalog, [dict(row)])
            select_track(added.tracks, row["track_id"])
            st.session_state[STATE_KEY] = rows
            st.session_state.pop(f"{key}_row", None)
            st.session_state[f"{key}_done"] = row["track_name"]
            st.rerun()
    tip("追加した曲は、このブラウザでサイトを開いている間だけ使えます（ページを再読み込みすると消えます）。"
               "残したいときは、「曲を追加する」ページで保存できます。")
