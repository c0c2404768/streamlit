"""CSVの受け取り口。小林担当の前処理に差し替えられる共通形式。"""
from dataclasses import dataclass
from io import BytesIO
import os
import traceback
from pathlib import Path
import unicodedata
from urllib.request import urlopen

import numpy as np
import pandas as pd
import pyarrow as pa
import streamlit as st
from music_app.tip import tip

from music_app.artist_aliases import JAPANESE_ARTIST_ALIASES

DATASET_URL = "https://huggingface.co/datasets/maharshipandya/spotify-tracks-dataset/resolve/refs%2Fconvert%2Fparquet/default/train/0000.parquet"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
CORE_FEATURES = ("tempo", "energy", "valence", "danceability")
FEATURES = (*CORE_FEATURES, "acousticness", "instrumentalness", "speechiness", "duration_min")
LABELS = {
    "tempo": "テンポ", "energy": "力強さ", "valence": "明るさ",
    "danceability": "ノリの良さ", "acousticness": "アコースティックらしさ",
    "instrumentalness": "インストらしさ", "speechiness": "話し声の多さ",
    "duration_min": "曲の長さ",
}
UNITS = {feature: "0〜1" for feature in FEATURES}
UNITS.update(tempo="BPM", duration_min="分")
META = ("track_id", "track_name", "artists")
TUNEBAT_CSV = Path(__file__).with_name("assets") / "tunebat_tracks.csv"
# 追加曲のアーティストごとのジャンル（Wikidata のジャンルを114ジャンルに対応させたもの、見つからない場合はアーティスト単位で判断したもの）
TUNEBAT_GENRES_CSV = Path(__file__).with_name("assets") / "tunebat_artist_genres.csv"
# 日本のアーティストの日本語表記（元データのローマ字表記 → 日本語名）。表示だけを変え、元データは変えない
JAPANESE_NAMES_CSV = Path(__file__).with_name("assets") / "artist_names_ja.csv"
TUNEBAT_PARQUET = TUNEBAT_CSV.with_suffix(".parquet")
ARTIST_ALIASES = {"gen hoshino": ("星野源", "ほしのげん"), "mariya takeuchi": ("竹内まりや", "たけうちまりや"),
                  **JAPANESE_ARTIST_ALIASES}  # 日本のアーティストは漢字・かなでも検索できるようにする


@dataclass
class Catalog:
    genre_rows: pd.DataFrame
    tracks: pd.DataFrame
    features: tuple[str, ...]
    report: dict[str, int]


def normalize_text(text) -> str:
    """全半角・英字の大文字小文字・連続空白をそろえる。"""
    return " ".join(unicodedata.normalize("NFKC", str(text)).casefold().split())


def read_csv_bytes(content: bytes) -> pd.DataFrame:
    try:
        return pd.read_csv(BytesIO(content), encoding="utf-8-sig", low_memory=False)
    except UnicodeDecodeError:
        return pd.read_csv(BytesIO(content), encoding="cp932", low_memory=False)


def read_table_bytes(content: bytes, file_name: str) -> pd.DataFrame:
    suffix = Path(file_name).suffix.casefold()
    if suffix == ".parquet":
        return pd.read_parquet(BytesIO(content))
    if suffix == ".csv":
        return read_csv_bytes(content)
    raise ValueError("CSVまたはParquetファイルを指定してください。")


def index_tracks(tracks: pd.DataFrame, genre_rows: pd.DataFrame) -> pd.DataFrame:
    tracks = tracks.copy().reset_index(drop=True)
    genres = genre_rows.groupby("track_id", sort=False).track_genre.agg(lambda values: " / ".join(sorted(set(values))))
    # 環境によっては map の結果が数値型（pyarrow の double）になり、fillna で文字を入れると
    # 「Could not convert '未登録' ... to double」になるため、文字の列として作り直す
    mapped = tracks.track_id.map(genres)
    tracks["genres"] = pd.Series(np.where(mapped.isna(), "未登録", mapped.astype(object)),
                                 index=tracks.index, dtype=object)
    tracks["_title"] = tracks.track_name.map(normalize_text)
    tracks["_artist"] = tracks.artists.map(normalize_text)
    if "_aliases" not in tracks:
        tracks["_aliases"] = ""
    aliases = tracks._aliases.fillna("").map(normalize_text)
    japanese = tracks._artist.map(lambda value: " ".join(alias for artist in value.split(";") for alias in ARTIST_ALIASES.get(artist.strip(), ())))
    # 別名も検索語と同じようにそろえる（「Official髭男dism」などを小文字・全角半角の違いなく探せるように）
    tracks["_search"] = tracks._title + " " + tracks._artist + " " + aliases + " " + japanese.map(normalize_text)
    return tracks


def prepare_catalog(raw: pd.DataFrame, source_label="CSV") -> Catalog:
    """genre_rowsは曲×ジャンル、tracksは曲IDごとに1行。元データは変更しない。"""
    missing = sorted(set(META) - set(raw.columns))
    if missing:
        raise ValueError("楽曲データに必要な列がありません: " + ", ".join(missing))
    df = raw.copy()
    if "track_genre" not in df:
        df["track_genre"] = pd.NA
    for column in (*META, "track_genre"):
        df[column] = df[column].astype("string").str.strip().replace("", pd.NA)
    if "data_sources" not in df:
        df["data_sources"] = source_label
    else:
        df["data_sources"] = df.data_sources.fillna(source_label)
    for column in ("popularity", "duration_ms", *FEATURES):
        if column in df:
            df[column] = pd.to_numeric(df[column], errors="coerce").replace([np.inf, -np.inf], np.nan)
    if "duration_ms" in df:
        df["duration_min"] = df["duration_ms"] / 60000
    for feature in FEATURES:
        if feature in df:
            valid = df[feature].gt(0) if feature in ("tempo", "duration_min") else df[feature].between(0, 1)
            df.loc[~valid, feature] = np.nan
    if "popularity" not in df:
        df["popularity"] = np.nan
    df.loc[~df.popularity.between(0, 100), "popularity"] = np.nan
    if "album_name" not in df:
        df["album_name"] = ""
    else:
        df["album_name"] = df.album_name.fillna("").astype(str)
    # メタデータと収録済みの推薦用4特徴を確認。追加特徴の欠損は項目別に扱う。
    required = [*META, *[f for f in CORE_FEATURES if f in df]]
    valid = df.dropna(subset=required)
    known_genres = valid.dropna(subset=["track_genre"])
    genre_rows = known_genres.drop_duplicates(["track_id", "track_genre"]).reset_index(drop=True)
    tracks = index_tracks(valid.drop_duplicates("track_id"), genre_rows)
    available = tuple(f for f in FEATURES if f in genre_rows and genre_rows[f].notna().any())
    report = {
        "入力行数": len(raw), "欠損・不正値による除外": len(df) - len(valid),
        "同一曲・同一ジャンルの重複除外": len(known_genres) - len(genre_rows),
        "ジャンル集計用の行数": len(genre_rows), "楽曲数": len(tracks),
        "ジャンル数": genre_rows.track_genre.nunique(),
    }
    return Catalog(genre_rows, tracks, available, report)


FILLED_FROM_ARTIST = "アーティストから補完"
ADDED_GENRE_SOURCES = (FILLED_FROM_ARTIST, "Wikidataから付与", "アーティストの調査から付与")


def main_artist(artists) -> str:
    """複数アーティスト（「;」区切り）のうち、先頭の名前をそろえた形で返す。"""
    return normalize_text(str(artists).split(";")[0])


def artist_genres(genre_rows: pd.DataFrame) -> dict[str, str]:
    """元データで、アーティストごとに曲数が最も多いジャンル（同数ならジャンル名順で先のもの）。"""
    rows = genre_rows.assign(_main=genre_rows.artists.map(main_artist))
    counts = rows.groupby(["_main", "track_genre"]).size().reset_index(name="count")
    best = counts.sort_values(["_main", "count", "track_genre"], ascending=[True, False, True]).drop_duplicates("_main")
    return dict(zip(best._main, best.track_genre))


def load_artist_genre_table(path=None) -> pd.DataFrame | None:
    path = TUNEBAT_GENRES_CSV if path is None else Path(path)
    if not path.is_file():
        return None
    table = pd.read_csv(path, encoding="utf-8-sig")
    table["_main"] = table.artist.map(main_artist)
    return table.drop_duplicates("_main")


def add_tunebat_tracks(catalog: Catalog, additional: pd.DataFrame, artist_table: pd.DataFrame | None = None) -> Catalog:
    """同じSpotify IDは統合。既存曲の音響値と既知ジャンルは変更しない。"""
    extra = prepare_catalog(additional, source_label="Tunebat").tracks
    tracks = catalog.tracks.set_index("track_id", drop=False).copy()
    overlap = set(tracks.index) & set(extra.track_id)
    for _, row in extra.loc[extra.track_id.isin(overlap)].iterrows():
        track_id = row.track_id
        previous = tracks.loc[track_id]
        tracks.at[track_id, "_aliases"] = " ".join(str(value) for value in (
            previous.get("_aliases", ""), previous.track_name, previous.artists, row.track_name, row.artists,
        ) if pd.notna(value))
        tracks.at[track_id, "track_name"] = row.track_name
        tracks.at[track_id, "artists"] = row.artists
        sources = str(previous.data_sources).split(" / ") + ["Tunebat"]
        tracks.at[track_id, "data_sources"] = " / ".join(dict.fromkeys(sources))
    new_tracks = extra.loc[~extra.track_id.isin(overlap)]
    tracks = pd.concat([tracks.reset_index(drop=True), new_tracks], ignore_index=True)
    tracks = index_tracks(tracks, catalog.genre_rows)
    # ジャンルが無い追加曲は、元データに同じアーティストの曲があれば、そのアーティストに多いジャンルで補う。
    # 音の特徴からの推測はしない。genre_rows（ジャンル比較の集計）には加えない。
    tracks["genre_source"] = np.where(tracks.genres.eq("未登録"), "未登録", "データセット")
    lookup = artist_genres(catalog.genre_rows)
    main = tracks.artists.map(main_artist)
    fill = tracks.genres.eq("未登録") & main.isin(lookup)
    tracks.loc[fill, "genres"] = main[fill].map(lookup)
    tracks.loc[fill, "genre_source"] = FILLED_FROM_ARTIST
    # それでも未登録の曲は、アーティストごとのジャンル表（出どころ付き）で付ける
    table = load_artist_genre_table() if artist_table is None else artist_table
    looked_up = pd.Series(False, index=tracks.index)
    if table is not None and len(table):
        genre_of = dict(zip(table._main, table.genre))
        source_of = dict(zip(table._main, table.genre_source))
        looked_up = tracks.genres.eq("未登録") & main.isin(genre_of)
        tracks.loc[looked_up, "genres"] = main[looked_up].map(genre_of)
        tracks.loc[looked_up, "genre_source"] = main[looked_up].map(source_of)
    report = dict(catalog.report)
    report.update({
        "元データの楽曲数": len(catalog.tracks), "追加ファイルの曲数": len(extra),
        "既存の楽曲IDと一致": len(overlap), "新規追加曲数": len(new_tracks),
        "楽曲数": len(tracks), "アーティストからジャンルを補完した曲数": int(fill.sum()),
        "ジャンル表で付けた曲数": int(looked_up.sum()),
        "ジャンル未登録の曲数": int(tracks.genres.eq("未登録").sum()),
    })
    return Catalog(catalog.genre_rows, tracks, catalog.features, report)


def dataset_source() -> tuple[str, int | None]:
    """実行時の作業フォルダではなく、このファイルの場所を基準に探す。"""
    configured = os.environ.get("SPOTIFY_DATASET_PATH")
    if configured:
        path = Path(configured).expanduser().resolve()
        return str(path), path.stat().st_mtime_ns
    for path in (
        REPOSITORY_ROOT / "data/dataset.parquet",
        REPOSITORY_ROOT / "apps/data/dataset.parquet",
        REPOSITORY_ROOT / "data/dataset.csv",
        REPOSITORY_ROOT / "apps/data/dataset.csv",
    ):
        if path.is_file():
            return str(path), path.stat().st_mtime_ns
    return DATASET_URL, None


def load_japanese_names(path: Path | None = None) -> dict[str, str]:
    """ローマ字表記（小文字・全角半角をそろえたもの）→ 日本語名 の対応表。ファイルがなければ空。"""
    path = JAPANESE_NAMES_CSV if path is None else path
    if not path.is_file():
        return {}
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    return {normalize_text(artist): name for artist, name in zip(table.artist, table.ja) if artist and name}


def japanese_artists(value, names: dict[str, str]):
    """「Gen Hoshino;LiSA」のような複数アーティストも1人ずつ日本語名に置き換える。対応表にない人はそのまま。"""
    if pd.isna(value):
        return value
    return ";".join(names.get(normalize_text(part), part.strip()) for part in str(value).split(";"))


JAPANESE_CHARS = "[\u3040-\u30ff\u4e00-\u9fff]"  # ひらがな・カタカナ・漢字（pyarrow の正規表現でも使える書き方）
JAPANESE_GENRES = r"(?:^|/ )j-(?:pop|rock|idol)(?: |$)"  # j-dance は海外のダンスホール曲も多いので使わない


REGIONS = {"all": "すべてのアーティスト", "japan": "日本のアーティスト", "overseas": "海外のアーティスト"}


def japanese_mask(tracks: pd.DataFrame) -> pd.Series:
    """日本のアーティストの曲か（データ読み込み時に付けた印。なければその場で判定する）。"""
    return tracks.japanese_artist.astype(bool) if "japanese_artist" in tracks else is_japanese_artist(tracks)


def tracks_in_region(tracks: pd.DataFrame, region: str) -> pd.DataFrame:
    """region が "japan" なら日本のアーティスト、"overseas" なら海外のアーティストの曲だけにする。"""
    if region not in ("japan", "overseas"):
        return tracks
    japan = japanese_mask(tracks)
    return tracks.loc[japan if region == "japan" else ~japan]


def is_japanese_artist(tracks: pd.DataFrame, names: dict[str, str] | None = None) -> pd.Series:
    """日本のアーティストの曲かどうか。次のどれかに当てはまれば日本とする。
    ・対応表に載っている（Wikidata で日本の歌手・グループとされた人。YOASOBI のように公式名がローマ字の人も含む）
    ・名前に漢字・かなが入っている
    ・J-POP・J-ROCK・J-IDOL のジャンルに入っている（アニメ・J-DANCE は海外の曲も多いので使わない）"""
    names = {} if names is None else names
    original = tracks["artists_romaji"] if "artists_romaji" in tracks else tracks.artists
    in_table = original.fillna("").map(lambda value: any(normalize_text(part) in names for part in str(value).split(";")))
    has_japanese = tracks.artists.fillna("").astype(str).str.contains(JAPANESE_CHARS, regex=True)
    japanese_genre = tracks.genres.fillna("").astype(str).str.contains(JAPANESE_GENRES, regex=True)
    return in_table | has_japanese | japanese_genre


def apply_japanese_names(catalog: Catalog, names: dict[str, str] | None = None) -> Catalog:
    """画面に出すアーティスト名を日本語名にする。元のローマ字は artists_romaji に残し、どちらでも検索できるようにする。
    似ている曲の計算やジャンルの補完は、置き換える前（ローマ字）のまま行う。"""
    names = load_japanese_names() if names is None else names
    if not names:
        return catalog
    tracks = catalog.tracks.copy()
    display = tracks.artists.map(lambda value: japanese_artists(value, names))
    changed = display.ne(tracks.artists) & display.notna()
    tracks["artists_romaji"] = tracks.artists
    tracks["artists"] = display
    tracks.loc[changed, "_search"] = tracks.loc[changed, "_search"] + " " + display[changed].map(normalize_text)
    tracks["japanese_artist"] = is_japanese_artist(tracks, names)
    genre_rows = catalog.genre_rows
    if "artists" in genre_rows:
        genre_rows = genre_rows.copy()
        genre_rows["artists"] = genre_rows.artists.map(lambda value: japanese_artists(value, names))
    report = dict(catalog.report)
    report["アーティスト名を日本語にした曲数"] = int(changed.sum())
    report["日本のアーティストの曲数"] = int(tracks.japanese_artist.sum())
    return Catalog(genre_rows, tracks, catalog.features, report)


# 大きな楽曲データは st.cache_resource で全員が同じものを共有する（st.cache_data だと再表示のたびに
# 約80MBのコピーが作られ、複数人で使うとメモリが足りなくなってアプリが止まるため）。
# 共有しているので、返したデータは書き換えないこと（変えるときは .copy() してから）。
@st.cache_resource(show_spinner=False, max_entries=2)
def load_catalog(source: str, modified: int | None = None, supplement_stamp: int | None = None,
                 source_label: str = "Spotify Tracks Dataset") -> Catalog:
    if source == DATASET_URL:
        with urlopen(source, timeout=45) as response:
            content = response.read()
        raw = read_table_bytes(content, "dataset.parquet")
    else:
        source_path = Path(source)
        raw = read_table_bytes(source_path.read_bytes(), source_path.name)
    catalog = prepare_catalog(raw, source_label=source_label)
    if supplement_stamp is not None:
        supplement_path = TUNEBAT_PARQUET if TUNEBAT_PARQUET.is_file() else TUNEBAT_CSV
        supplement = read_table_bytes(supplement_path.read_bytes(), supplement_path.name)
        catalog = add_tunebat_tracks(catalog, supplement)
    return apply_japanese_names(catalog)


@st.cache_resource(show_spinner=False, max_entries=2)  # アップロードごとに残り続けないよう上限を付ける
def load_uploaded_catalog(content: bytes, file_name: str = "upload.csv") -> Catalog:
    return apply_japanese_names(prepare_catalog(read_table_bytes(content, file_name)))


def catalog_for_page() -> Catalog:
    """各ページで同じデータを取得。公開データか手元のCSV・Parquetを使える。"""
    if "catalog_upload_bytes" not in st.session_state and "catalog_csv_bytes" in st.session_state:
        st.session_state["catalog_upload_bytes"] = st.session_state.pop("catalog_csv_bytes")
        st.session_state["catalog_upload_name"] = "upload.csv"
    section = st.sidebar.expander("調べたい曲がなかった場合は", icon=":material/library_add:",
                                  expanded=st.session_state.pop("open_add_song", False))
    paste_area, file_area = section.container(), section.container()
    with file_area:
        st.divider()
        st.caption("楽曲データをまとめて入れ替える場合")
        upload_version = st.session_state.get("catalog_upload_version", 0)
        uploaded = st.file_uploader("楽曲ファイル（CSV・Parquet）", type=["csv", "parquet"], key=f"_catalog_upload_{upload_version}")
        if uploaded is not None:
            st.session_state["catalog_upload_bytes"] = uploaded.getvalue()
            st.session_state["catalog_upload_name"] = uploaded.name
        if st.session_state.get("catalog_upload_bytes") is not None:
            st.caption("アップロードしたデータを使用中")
            if st.button("標準データに戻す", key="_catalog_reset"):
                st.session_state.pop("catalog_upload_bytes", None)
                st.session_state.pop("catalog_upload_name", None)
                st.session_state["catalog_upload_version"] = upload_version + 1
                st.rerun()
        elif os.environ.get("SPOTIFY_DATASET_PATH"):
            st.caption("環境変数で指定したデータを使用中")
        else:
            st.caption("標準データ：Spotify Tracks Dataset ＋ Tunebat追加曲")
    try:
        with st.spinner("楽曲データを読み込んでいます…"):
            if st.session_state.get("catalog_upload_bytes") is not None:
                catalog = load_uploaded_catalog(
                    st.session_state["catalog_upload_bytes"],
                    st.session_state.get("catalog_upload_name", "upload.csv"),
                )
            else:
                supplement_path = TUNEBAT_PARQUET if TUNEBAT_PARQUET.is_file() else TUNEBAT_CSV
                stamp = supplement_path.stat().st_mtime_ns if supplement_path.is_file() and not os.environ.get("SPOTIFY_DATASET_PATH") else None
                source_label = "指定したデータ" if os.environ.get("SPOTIFY_DATASET_PATH") else "Spotify Tracks Dataset"
                catalog = load_catalog(*dataset_source(), supplement_stamp=stamp, source_label=source_label)
    except (OSError, ValueError, UnicodeError, pd.errors.ParserError, pa.ArrowException) as exc:
        st.error("楽曲データを読み込めませんでした。ネットワーク接続を確認するか、左の「調べたい曲がなかった場合は」からCSVまたはParquetを選んでください。")
        with st.expander("エラーの詳細"):
            st.code(f"{type(exc).__name__}: {exc}\n\n{traceback.format_exc()}", language=None)
        st.stop()
    if catalog.tracks.empty:
        st.warning("利用できる楽曲が0件です。データの内容を確認してください。")
        st.stop()
    # Tunebat の曲ページを貼り付けて追加した曲（このブラウザで開いている間だけ）
    from music_app.paste import STATE_KEY, TUNEBAT_URL, add_user_tracks, render_paste_box
    catalog = add_user_tracks(catalog, st.session_state.get(STATE_KEY, []))
    with paste_area:
        tip("Tunebat（曲のテンポや明るさなどを調べられるサイト）で曲のページを開き、"
                   "Ctrl+A → Ctrl+C でコピーして下に貼り付けると、その曲を追加して調べられます。")
        st.link_button("Tunebat を開く", TUNEBAT_URL, icon=":material/open_in_new:", width="stretch")
        st.page_link("pages/曲を追加する.py", label="やり方を見る（画像つき）", icon=":material/help:")
        render_paste_box(catalog, key="_side_paste", compact=True)
    return catalog
