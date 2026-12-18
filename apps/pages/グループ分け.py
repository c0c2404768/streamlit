import hashlib

import numpy as np
import streamlit as st
from music_app.tip import tip
import pandas as pd
import plotly.graph_objects as go
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from music_app.data import catalog_for_page
from music_app.paste import PASTED_SOURCE
from music_app.similar import find_similar, render_spotify_player, spotify_url, standardized_matrix
from music_app.selection import clear_selection, selected_track

st.set_page_config(
    page_title="グループ分け - おとなり",
    page_icon="",
    layout="wide"
)


def clear_group_selection():
    clear_selection()
    st.session_state["_group_filter_source_track_id"] = None
    st.session_state["_group_mood_filter_all"] = "すべて表示"
    st.session_state["_group_play_track_id"] = None


# ---------------------------------------------------------
# 1. 共通関数でデータ取得 ＋ KMeans法による3グループ自動分類
# ---------------------------------------------------------
FEATURES = ["tempo", "energy", "valence", "danceability"]


# 全員で同じ結果を共有する（st.cache_data だと再表示のたびに約90MBのコピーが作られるため）。
# 共有しているので、返した df は書き換えないこと（変えるときは .copy() してから）。
@st.cache_resource(show_spinner="グループ分けを計算しています…", max_entries=2)
def _cluster_base_tracks(tracks: pd.DataFrame):
    df = tracks.copy()

    # 列名の自動判別（music_app.data のカラム名に柔軟に対応）
    track_col = next((c for c in ["track_name", "name", "title", "song_name", "曲名"] if c in df.columns), df.columns[0])
    artist_col = next((c for c in ["artist_name", "artists", "artist", "アーティスト"] if c in df.columns), df.columns[1])

    df = df.dropna(subset=FEATURES).copy()

    # 4つの音響特徴量を標準化してKMeans法（3グループ）で分類
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(df[FEATURES])

    kmeans = KMeans(n_clusters=3, random_state=42, n_init=10)
    df["cluster"] = kmeans.fit_predict(X_scaled)

    # クラスタごとの特徴（Valence・Energyの平均値）から自動でラベルを割り当て
    cluster_means = df.groupby("cluster")[["valence", "energy"]].mean()
    pop_cluster = cluster_means["valence"].idxmax()
    remaining = cluster_means.drop(index=pop_cluster)
    rock_cluster = remaining["energy"].idxmax()
    chill_cluster = remaining.drop(index=rock_cluster).index[0]

    label_map = {
        pop_cluster: "ポップ・ハッピー系（明るい・気分が上がる）",
        chill_cluster: "バラード・チル系（静か・落ち着き）",
        rock_cluster: "ロック・エナジー系（激しい・スピード感）",
    }
    df["ムード（グループ）"] = df["cluster"].map(label_map)
    return df, track_col, artist_col, scaler, kmeans, label_map


def get_clustered_catalog(tracks: pd.DataFrame):
    # catalog_for_page() は画面の部品（データの設定）を出すので、キャッシュする関数の外で呼ぶ
    # 貼り付けで追加した曲は、人ごとにデータが変わる。全曲で KMeans をやり直すと人数分の計算とメモリが要るので、
    # 元データだけで分けたグループに、追加曲を一番近いグループとして振り分ける。
    added = tracks["data_sources"].eq(PASTED_SOURCE) if "data_sources" in tracks else pd.Series(False, index=tracks.index)
    if not added.any():
        df, track_col, artist_col, _, _, _ = _cluster_base_tracks(tracks)
        return df, track_col, artist_col
    df, track_col, artist_col, scaler, kmeans, label_map = _cluster_base_tracks(tracks.loc[~added])
    extra = tracks.loc[added].dropna(subset=FEATURES)
    if extra.empty:
        return df, track_col, artist_col
    extra = extra.copy()
    extra["cluster"] = kmeans.predict(scaler.transform(extra[FEATURES]))
    extra["ムード（グループ）"] = extra["cluster"].map(label_map)
    return pd.concat([df, extra]), track_col, artist_col


@st.cache_data(show_spinner="近い楽曲を検索しています…", max_entries=64)
def _similar_order(tracks: pd.DataFrame, track_id: str):
    # 全曲の表（約60MB）を曲ごとに保存するとメモリが増え続けるので、並び順と距離だけを保存する
    result = find_similar(
        tracks,
        standardized_matrix(tracks),
        track_id,
        top_n=len(tracks),
        method="euc",
    )
    return result.index.to_numpy(), result["distance"].to_numpy()


def get_similar_tracks(tracks: pd.DataFrame, track_id: str) -> pd.DataFrame:
    order, distance = _similar_order(tracks, track_id)
    result = tracks.loc[order].copy()
    result["distance"] = distance
    result.insert(0, "rank", range(1, len(result) + 1))
    result["url"] = result.track_id.map(spotify_url)
    return result


MOOD_MAP_LIMIT_PER_GROUP = 25
MOOD_COLORS = {
    "ポップ・ハッピー系（明るい・気分が上がる）": "#FACC15",
    "バラード・チル系（静か・落ち着き）": "#38BDF8",
    "ロック・エナジー系（激しい・スピード感）": "#FB7185",
}


def nearest_tracks(tracks: pd.DataFrame, limit: int) -> pd.DataFrame:
    if tracks.empty:
        return tracks
    popularity_order = -tracks["popularity"].fillna(float("-inf"))
    ranked = tracks.assign(_popularity_order=popularity_order)
    return ranked.nsmallest(limit, ["distance", "_popularity_order"]).drop(columns="_popularity_order")


def select_mood_map_tracks(
    tracks: pd.DataFrame,
    rank_by_distance: bool,
    reserved_mood=None,
    reserved_track_id=None,
) -> pd.DataFrame:
    mood_map_groups = []
    for mood, mood_tracks in tracks.groupby("ムード（グループ）", sort=False):
        reserved_track_mask = (
            mood_tracks["track_id"].astype(str).eq(str(reserved_track_id))
            if reserved_track_id is not None
            else pd.Series(False, index=mood_tracks.index)
        )
        limit = (
            MOOD_MAP_LIMIT_PER_GROUP
            - int(mood == reserved_mood)
            - int(reserved_track_mask.any())
        )
        mood_tracks = mood_tracks.loc[~reserved_track_mask]
        if rank_by_distance:
            mood_map_groups.append(nearest_tracks(mood_tracks, limit))
        else:
            mood_map_groups.append(
                mood_tracks.sample(
                    n=min(len(mood_tracks), limit),
                    random_state=0,
                )
            )
    return pd.concat(mood_map_groups) if mood_map_groups else tracks.copy()


def plotly_selected_track_id(event):
    selection = getattr(event, "selection", None)
    if selection is None and hasattr(event, "get"):
        selection = event.get("selection")
    points = getattr(selection, "points", None)
    if points is None and hasattr(selection, "get"):
        points = selection.get("points", [])
    for point in reversed(points or []):
        point_id = point.get("id") if hasattr(point, "get") else None
        if point_id:
            return str(point_id)
        customdata = point.get("customdata") if hasattr(point, "get") else None
        if isinstance(customdata, (list, tuple)) and customdata:
            return str(customdata[0])
        if isinstance(customdata, str):
            return customdata
    return None


def dataframe_selected_row_indices(event):
    selection = getattr(event, "selection", None)
    if selection is None and hasattr(event, "get"):
        selection = event.get("selection")
    rows = getattr(selection, "rows", None)
    if rows is None and hasattr(selection, "get"):
        rows = selection.get("rows", [])
    return rows or []


df, TRACK_COL, ARTIST_COL = get_clustered_catalog(catalog_for_page().tracks)
selected_song = selected_track(df)
selected_track_id = str(selected_song["track_id"]) if selected_song is not None else None
if ("_group_player_source_track_id" not in st.session_state or
        st.session_state["_group_player_source_track_id"] != selected_track_id):
    st.session_state["_group_player_source_track_id"] = selected_track_id
    st.session_state["_group_play_track_id"] = selected_track_id

# ---------------------------------------------------------
# 2. タイトル・導入文
# ---------------------------------------------------------
st.title("グループ分け")
st.write("楽曲の音響特徴量をもとに自動分類された3つのグループを、ムードやBPMで絞り込めます。曲名で探す場合は「曲の検索・選択」ページをご利用ください。")

# ---------------------------------------------------------
# 3. 楽曲絞り込みUI
# ---------------------------------------------------------
with st.container(border=True):
    st.subheader("楽曲の絞り込み")
    if selected_song is not None:
        st.info(f"選択中の曲: {selected_song['track_name']} / {selected_song['artists']}")
        st.caption(f"ムード: {selected_song['ムード（グループ）']}")
    col1, col2 = st.columns(2)
    mood_options = [
        "すべて表示",
        "ポップ・ハッピー系（明るい・気分が上がる）",
        "バラード・チル系（静か・落ち着き）",
        "ロック・エナジー系（激しい・スピード感）"
    ]
    mood_filter_key = "_group_mood_filter_all"
    source_track_key = "_group_filter_source_track_id"
    if (
        source_track_key not in st.session_state
        or st.session_state[source_track_key] != selected_track_id
        or mood_filter_key not in st.session_state
    ):
        st.session_state[source_track_key] = selected_track_id
        st.session_state[mood_filter_key] = mood_options[0]
    else:
        if st.session_state.get(mood_filter_key) not in mood_options:
            st.session_state[mood_filter_key] = mood_options[0]

    with col1:
        selected_mood = st.selectbox(
            "ムード（グループ）を選択",
            mood_options,
            key=mood_filter_key
        )
        tip("初期状態はすべて表示です。必要に応じてムードを選んで絞り込めます。")

    with col2:
        min_bpm = int(df["tempo"].min())
        max_bpm = int(df["tempo"].max())
        bpm_range = st.slider(
            "BPM（テンポ）の範囲",
            min_value=min_bpm,
            max_value=max_bpm,
            value=(min_bpm, max_bpm)
        )

    if selected_song is not None:
        st.button(
            "選択曲をクリア",
            key="_group_clear_selected_song",
            help="共有している選択曲を解除し、ムードの絞り込みを初期状態に戻します。",
            on_click=clear_group_selection,
        )

# ---------------------------------------------------------
# 4. 絞り込み処理（フィルタリング）
# ---------------------------------------------------------
has_selected_song = selected_song is not None
if has_selected_song:
    filtered_df = get_similar_tracks(df, selected_track_id)
else:
    filtered_df = df

if selected_mood != "すべて表示":
    filtered_df = filtered_df[filtered_df["ムード（グループ）"] == selected_mood]

filtered_df = filtered_df[
    (filtered_df["tempo"] >= bpm_range[0]) &
    (filtered_df["tempo"] <= bpm_range[1])
]
DISPLAY_RESULT_LIMIT = 100
search_results = (
    nearest_tracks(filtered_df, DISPLAY_RESULT_LIMIT)
    if has_selected_song
    else filtered_df.head(DISPLAY_RESULT_LIMIT)
)
result_set_signature = hashlib.sha1(
    "\0".join(search_results["track_id"].astype(str).tolist()).encode("utf-8")
).hexdigest()[:12]
table_selected_track_id = st.session_state.get("_group_table_selected_track_id")
table_selection_source = st.session_state.get("_group_table_selection_source")
table_selection_revision = st.session_state.get("_group_table_selection_revision", 0)
if table_selected_track_id is not None and not (
    str(table_selected_track_id) == selected_track_id
    or filtered_df["track_id"].astype(str).eq(str(table_selected_track_id)).any()
):
    table_selected_track_id = None
    st.session_state["_group_table_selected_track_id"] = None
    st.session_state["_group_table_selection_source"] = None
    table_selection_source = None
table_selection_changed = (
    table_selected_track_id
    != st.session_state.get("_group_table_selection_applied_id")
    or table_selection_revision
    != st.session_state.get("_group_table_selection_applied_revision", 0)
)

st.divider()

# ---------------------------------------------------------
# 5. 楽曲ムードマップ（散布図）と検索結果の表示
# ---------------------------------------------------------
st.subheader("楽曲ムードマップ（Valence × Energy）")
map_df = select_mood_map_tracks(
    filtered_df,
    rank_by_distance=has_selected_song,
    reserved_mood=selected_song["ムード（グループ）"] if selected_song is not None else None,
    reserved_track_id=(
        table_selected_track_id
        if table_selection_source == "table"
        and table_selected_track_id != selected_track_id
        else None
    ),
)
hovertemplate = (
    "<b>%{customdata[1]}</b> / %{customdata[4]}<br>"
    "ムードグループ: %{customdata[3]}<br>"
    "Valence（明るさ）: %{customdata[5]:.3f}<br>"
    "Energy（激しさ）: %{customdata[6]:.3f}<br>"
    "BPM（tempo）: %{customdata[2]:.1f}<br>"
    "Danceability: %{customdata[7]:.3f}<br>"
    "%{customdata[8]}<extra></extra>"
)
fig = go.Figure()
for mood, color in MOOD_COLORS.items():
    group = map_df.loc[map_df["ムード（グループ）"].eq(mood)]
    if group.empty:
        continue
    customdata = [
        [
            str(row["track_id"]),
            str(row[TRACK_COL]),
            row["tempo"],
            mood,
            str(row[ARTIST_COL]),
            row["valence"],
            row["energy"],
            row["danceability"],
            "通常の曲",
        ]
        for _, row in group.iterrows()
    ]
    fig.add_trace(go.Scatter(
        x=group["valence"],
        y=group["energy"],
        ids=group["track_id"].astype(str),
        customdata=customdata,
        mode="markers",
        marker={
            "size": 9,
            "color": color,
            "opacity": 0.82,
            "line": {"color": "rgba(255,255,255,0.35)", "width": 1},
        },
        name=mood,
        hovertemplate=hovertemplate,
    ))
fig.update_layout(
    template="plotly_dark",
    paper_bgcolor="#2B2D33",
    plot_bgcolor="#2B2D33",
    font={"color": "#CBD5E1"},
    xaxis={
        "title": {"text": "Valence（明るさ）", "font": {"color": "#E2E8F0"}},
        "gridcolor": "rgba(148,163,184,0.18)",
        "zerolinecolor": "rgba(148,163,184,0.30)",
        "linecolor": "rgba(148,163,184,0.30)",
        "tickfont": {"color": "#CBD5E1"},
    },
    yaxis={
        "title": {"text": "Energy（激しさ）", "font": {"color": "#E2E8F0"}},
        "gridcolor": "rgba(148,163,184,0.18)",
        "zerolinecolor": "rgba(148,163,184,0.30)",
        "linecolor": "rgba(148,163,184,0.30)",
        "tickfont": {"color": "#CBD5E1"},
    },
    hoverlabel={"bgcolor": "#1E293B", "font": {"color": "#F8FAFC"}},
    height=720,
    legend=dict(
        orientation="h",
        yanchor="bottom",
        y=1.02,
        xanchor="left",
        x=0,
        font={"color": "#E2E8F0"},
    ),
)
if selected_song is not None:
    selected_customdata = [[
        str(selected_song["track_id"]),
        str(selected_song[TRACK_COL]),
        selected_song["tempo"],
        selected_song["ムード（グループ）"],
        str(selected_song[ARTIST_COL]),
        selected_song["valence"],
        selected_song["energy"],
        selected_song["danceability"],
        "★ 曲の検索・選択で選択中",
    ]]
    fig.add_trace(go.Scatter(
        x=[selected_song["valence"]],
        y=[selected_song["energy"]],
        ids=[str(selected_song["track_id"])],
        customdata=selected_customdata,
        mode="markers",
        marker={"size": 21, "symbol": "star", "color": "#FFFFFF", "line": {"width": 3, "color": "#111827"}},
        name="選択中の曲",
        hovertemplate=hovertemplate,
    ))
if (
    table_selection_source == "table"
    and table_selected_track_id is not None
    and table_selected_track_id != selected_track_id
):
    table_selected_rows = filtered_df.loc[
        filtered_df["track_id"].astype(str).eq(str(table_selected_track_id))
    ]
    if table_selected_rows.empty:
        table_selected_rows = df.loc[
            df["track_id"].astype(str).eq(str(table_selected_track_id))
        ]
    table_selected_song = table_selected_rows.iloc[0]
    table_selected_customdata = [[
        str(table_selected_song["track_id"]),
        str(table_selected_song[TRACK_COL]),
        table_selected_song["tempo"],
        table_selected_song["ムード（グループ）"],
        str(table_selected_song[ARTIST_COL]),
        table_selected_song["valence"],
        table_selected_song["energy"],
        table_selected_song["danceability"],
        "◇ 一覧から選択中",
    ]]
    fig.add_trace(go.Scatter(
        x=[table_selected_song["valence"]],
        y=[table_selected_song["energy"]],
        ids=[str(table_selected_song["track_id"])],
        customdata=table_selected_customdata,
        mode="markers",
        marker={"size": 20, "symbol": "diamond", "color": "#FFFFFF", "line": {"width": 3, "color": "#111827"}},
        name="一覧から選択中の曲",
        hovertemplate=hovertemplate,
    ))
map_signature = hashlib.sha1(
    "\0".join([
        selected_track_id or "",
        result_set_signature,
        selected_mood,
        str(bpm_range),
        str(table_selection_revision),
        str(len(filtered_df)),
    ]).encode("utf-8")
).hexdigest()[:12]
map_widget_key = f"_group_mood_map_{map_signature}"
map_event = st.plotly_chart(
    fig,
    key=map_widget_key,
    width="stretch",
    on_select="rerun",
    selection_mode="points",
)
clicked_track_id = plotly_selected_track_id(map_event)
available_track_ids = set(map_df["track_id"].astype(str))
if selected_song is not None:
    available_track_ids.add(str(selected_song["track_id"]))
if table_selected_track_id is not None:
    available_track_ids.add(str(table_selected_track_id))
selected_map_track_id = (
    clicked_track_id if clicked_track_id in available_track_ids else None
)
previous_map_selection = st.session_state.get("_group_map_selection_state")
if table_selection_changed:
    if table_selection_source == "table" and table_selected_track_id is not None:
        st.session_state["_group_play_track_id"] = str(table_selected_track_id)
    else:
        st.session_state["_group_play_track_id"] = selected_track_id
elif selected_map_track_id is not None:
    table_selected_track_id = selected_map_track_id
    table_selection_source = "map"
    st.session_state["_group_table_selected_track_id"] = table_selected_track_id
    st.session_state["_group_table_selection_source"] = table_selection_source
    st.session_state["_group_play_track_id"] = clicked_track_id
elif table_selection_source == "map":
    if previous_map_selection is not None:
        (
            previous_map_key,
            previous_track_id,
            previous_source_track_id,
        ) = previous_map_selection
        if previous_track_id is not None and (
            previous_map_key == map_widget_key
            or previous_source_track_id == selected_track_id
        ):
            table_selected_track_id = None
            table_selection_source = None
            st.session_state["_group_table_selected_track_id"] = None
            st.session_state["_group_table_selection_source"] = None
            st.session_state["_group_play_track_id"] = None
    if table_selected_track_id is not None:
        st.session_state["_group_play_track_id"] = str(table_selected_track_id)
elif table_selection_source == "table" and table_selected_track_id is not None:
    st.session_state["_group_play_track_id"] = str(table_selected_track_id)
else:
    st.session_state["_group_play_track_id"] = selected_track_id
st.session_state["_group_table_selection_applied_id"] = table_selected_track_id
st.session_state["_group_table_selection_applied_revision"] = table_selection_revision
st.session_state["_group_map_selection_state"] = (
    map_widget_key,
    selected_map_track_id,
    selected_track_id,
)
play_track_id = st.session_state.get("_group_play_track_id")
if play_track_id not in available_track_ids:
    play_track_id = None
    st.session_state["_group_play_track_id"] = None

st.subheader("試聴プレイヤー")
if play_track_id is None:
    st.info("ムードマップ上の点をクリックすると、その楽曲を試聴できます。")
else:
    play_track = df.loc[df["track_id"].astype(str).eq(str(play_track_id))].iloc[0]
    from music_app.artwork import artwork, tile
    st.html(tile(dict(track_id=play_track_id, track_name=play_track[TRACK_COL], artists=play_track[ARTIST_COL]), artwork([play_track_id])))
    st.write(f"ムードグループ：{play_track['ムード（グループ）']}")
    render_spotify_player(play_track["track_id"], play_track[TRACK_COL], play_track[ARTIST_COL])

supplementary_notes = []
if has_selected_song:
    supplementary_notes.append(
        f"BPM範囲に合う楽曲から、選択曲との距離が近い順に各ムード最大"
        f"{MOOD_MAP_LIMIT_PER_GROUP}曲（選択曲★を含め最大75曲）を表示しています。"
    )
elif len(filtered_df) > len(map_df):
    supplementary_notes.append(
        f"BPM範囲に合う楽曲から各ムード最大{MOOD_MAP_LIMIT_PER_GROUP}曲"
        "（合計最大75曲）を表示しています。"
    )
elif selected_mood != "すべて表示":
    supplementary_notes.append(
        f"「{selected_mood}」とBPM範囲に合う楽曲を表示しています。"
    )
if selected_song is not None:
    supplementary_notes.append("★は「曲の検索・選択」で選んだ曲です。")
if has_selected_song and len(filtered_df) > DISPLAY_RESULT_LIMIT:
    supplementary_notes.append(
        f"値が近い順に上位{DISPLAY_RESULT_LIMIT}曲を表示しています。"
    )
elif len(filtered_df) > DISPLAY_RESULT_LIMIT:
    supplementary_notes.append(
        f"該当曲一覧は先頭{DISPLAY_RESULT_LIMIT}曲まで表示しています。条件を追加すると絞り込めます。"
    )
if supplementary_notes:
    tip(supplementary_notes)

result_title = "選択曲に値が近い楽曲" if has_selected_song else "該当する楽曲"
st.subheader(f"{result_title}（該当: {len(filtered_df):,}曲）")
if selected_song is None:
    if st.button(
        "曲を検索・選択してムードマップに表示",
        key="_group_search",
        icon=":material/search:",
        type="primary",
        width="stretch",
    ):
        st.switch_page("pages/曲の検索・選択.py")
table_results = search_results.copy()
if table_selected_track_id is not None and not table_results["track_id"].astype(str).eq(
    str(table_selected_track_id)
).any():
    selected_rows = filtered_df.loc[
        filtered_df["track_id"].astype(str).eq(str(table_selected_track_id))
    ]
    if selected_rows.empty:
        selected_rows = df.loc[
            df["track_id"].astype(str).eq(str(table_selected_track_id))
        ]
    if not selected_rows.empty:
        table_results = pd.concat(
            [table_results, selected_rows.head(1)],
            ignore_index=True,
        )
table_results = table_results.reset_index(drop=True)
result_table_signature = hashlib.sha1(
    "\0".join([
        *table_results["track_id"].astype(str).tolist(),
        table_selected_track_id or "",
    ]).encode("utf-8")
).hexdigest()[:12]
result_table_key = f"_group_results_{result_table_signature}"
selection_default = None
if table_selected_track_id is not None:
    selected_row_indices = np.flatnonzero(
        table_results["track_id"].astype(str).eq(str(table_selected_track_id)).to_numpy()
    )
    if len(selected_row_indices):
        selection_default = {"selection": {"rows": [int(selected_row_indices[0])]}}


def on_result_selection():
    row_indices = dataframe_selected_row_indices(
        st.session_state.get(result_table_key)
    )
    selected_id = None
    if row_indices:
        row_index = row_indices[-1]
        if isinstance(row_index, (int, np.integer)) and 0 <= row_index < len(table_results):
            selected_id = str(table_results.iloc[row_index]["track_id"])
    st.session_state["_group_table_selected_track_id"] = selected_id
    st.session_state["_group_table_selection_source"] = (
        "table" if selected_id is not None else None
    )
    st.session_state["_group_table_selection_revision"] = (
        st.session_state.get("_group_table_selection_revision", 0) + 1
    )


display_df = table_results[[TRACK_COL, ARTIST_COL, "ムード（グループ）", "tempo"]].rename(columns={
    TRACK_COL: "曲名",
    ARTIST_COL: "アーティスト",
    "tempo": "BPM"
})
if has_selected_song:
    display_df["特徴距離"] = table_results["distance"].round(3).to_numpy()
st.caption("表の行またはムードマップの点を選ぶと、同じ楽曲が選択され、試聴対象も切り替わります。")
st.dataframe(
    display_df,
    width="stretch",
    hide_index=True,
    key=result_table_key,
    on_select=on_result_selection,
    selection_mode="single-row",
    selection_default=selection_default,
)
if len(table_results) > len(search_results):
    st.caption("上位100曲に加え、選択中の曲も一覧に表示しています。")
st.divider()

# ---------------------------------------------------------
# 6. 各グループ（ムード）の特徴と分析の仕組み
# ---------------------------------------------------------
st.subheader("各グループ（ムード）の特徴と分析の仕組み")
st.markdown("""
- **分類方法:** KMeans法で全楽曲を3つのグループに自動分類
- **使用する音響特徴量:** `tempo`、`energy`、`valence`、`danceability`
""")

c1, c2, c3 = st.columns(3)
with c1:
    st.markdown("### バラード・チル系", help="静かで落ち着いた雰囲気の楽曲")
    st.markdown("""
- **特徴:** Energy（激しさ）・Valence（明るさ）ともに低く、テンポもゆったりめ。
- **おすすめシーン:** 夜のリラックスタイム、作業用BGM、静かに聴き入りたい時。
""")

with c2:
    st.markdown("### ポップ・ハッピー系", help="メロディーが明るく気分が上がる楽曲")
    st.markdown("""
- **特徴:** Valence（明るさ）と Danceability（踊りやすさ）が最も高く、軽快なリズム。
- **おすすめシーン:** ドライブ、朝の通勤・通学、楽しい気分になりたい時。
""")

with c3:
    st.markdown("### ロック・エナジー系", help="スピード感や激しさが前面に出ている楽曲")
    st.markdown("""
- **特徴:** Energy（激しさ）と BPM（テンポ）が非常に高く、力強いサウンド。
- **おすすめシーン:** 運動・ワークアウト、気分を奮い立たせたい時。
""")

with st.expander("グループごとの平均値データと分析の根拠を見る"):
    st.subheader("各グループの音響特徴量（平均値）")
    mean_df = df.groupby("ムード（グループ）")[["tempo", "energy", "valence", "danceability"]].mean().round(2)
    st.dataframe(mean_df, width="stretch")
    st.markdown("""
    *💡 分析のポイント（なぜこの散布図なのか？）*
    - 4つの指標のうち、特に **Energy（激しさ）** と **Valence（明るさ）** の2軸を組み合わせることで、3つのグループが最も明確に分離されることが確認されています。
    - `tempo` や `danceability` は単体ではグループ間の重なりが大きいため、絞り込みの補助指標として活用しています。
    """)
