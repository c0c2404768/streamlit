"""ホームの「おすすめ曲」：検索履歴（検索した言葉・選んだ曲）から、好みに近い曲を選ぶ。
履歴がないときは、人気の曲を並べる。"""
import numpy as np
import pandas as pd
import streamlit as st

from music_app.data import main_artist

COUNT = 20           # 並べる曲の数
RECENT = 8           # 新しいほうから何件の履歴を使うか
PER_QUERY = 3        # 検索した言葉1つにつき、手がかりにする曲の数
PER_ARTIST = 2       # 同じアーティストは何曲まで並べるか
FADE = 0.75          # 古い履歴ほど重みを下げる（1つ古くなるごとに0.75倍）


def popular(tracks: pd.DataFrame, count=COUNT, exclude=()) -> pd.DataFrame:
    """人気度の高い順に、同じアーティストが続かないように選ぶ。"""
    pool = tracks.loc[tracks.popularity.notna() & ~tracks.track_id.isin(list(exclude))]
    pool = pool.nlargest(count * 8, "popularity")
    return pool.loc[~pool.artists.map(main_artist).duplicated()].head(count)


def seeds(tracks: pd.DataFrame, entries: list[dict]) -> dict[str, float]:
    """履歴から手がかりにする曲（曲ID → 重み）を選ぶ。新しい履歴ほど重い。"""
    from music_app.search import search_tracks

    known = set(tracks.track_id)
    weights: dict[str, float] = {}
    for age, row in enumerate(list(reversed(entries))[:RECENT]):
        weight = FADE ** age
        if row.get("kind") == "pick":
            found = [row["track_id"]] if row.get("track_id") in known else []
        else:
            found = list(search_tracks(tracks, row.get("text", "")).track_id.head(PER_QUERY))
        for rank, track_id in enumerate(found):
            weights[track_id] = weights.get(track_id, 0) + weight * (1 if rank == 0 else 0.6)
    return weights


@st.cache_resource(show_spinner=False, max_entries=2, hash_funcs={pd.DataFrame: id})
def prepared(tracks: pd.DataFrame) -> dict:
    """曲の表ごとに1回だけ作る下準備（全員で共有）。毎回10万曲を文字で処理すると重いため。"""
    from music_app.similar import FEATURES
    values = tracks[list(FEATURES)].to_numpy(dtype=float)
    std = values.std(axis=0)
    genre_positions: dict[str, list[int]] = {}
    for position, genres in enumerate(tracks.genres.astype(str)):
        for genre in genres.split(" / "):
            genre_positions.setdefault(genre, []).append(position)
    return {
        "matrix": (values - values.mean(axis=0)) / np.where(std == 0, 1, std),
        "main": tracks.artists.map(main_artist).to_numpy(dtype=object),
        "genres": {g: np.array(p) for g, p in genre_positions.items() if g != "未登録"},
        "popularity": tracks.popularity.fillna(0).to_numpy(dtype=float) / 100,
        "song": (tracks._title.astype(str) + "\0" + tracks._artist.astype(str)).to_numpy(dtype=object),
        "position": pd.Series(np.arange(len(tracks)), index=tracks.track_id.to_numpy()).groupby(level=0).first(),
    }


def recommend(tracks: pd.DataFrame, entries: list[dict], count=COUNT) -> tuple[pd.DataFrame, bool]:
    """おすすめ曲を count 曲返す。2つ目の値は、履歴をもとに選んだかどうか。
    手がかりの曲の4特徴の平均に近い曲ほど上に来る。同じジャンル・同じアーティストの曲、人気の曲も少し上げる。"""
    weights = seeds(tracks, entries)
    if not weights:
        return popular(tracks, count), False
    ready = prepared(tracks)
    seed_pos = ready["position"].loc[list(weights)].to_numpy()
    seed_w = np.array(list(weights.values()))

    matrix = ready["matrix"]
    center = (matrix[seed_pos] * seed_w[:, None]).sum(axis=0) / seed_w.sum()
    closeness = 1 / (1 + np.linalg.norm(matrix - center, axis=1))

    genre_weight: dict[str, float] = {}
    for genres, weight in zip(tracks.genres.iloc[seed_pos], seed_w):
        for genre in str(genres).split(" / "):
            if genre in ready["genres"]:
                genre_weight[genre] = genre_weight.get(genre, 0) + weight
    genre_score = np.zeros(len(tracks))
    top = max(genre_weight.values(), default=1)
    for genre, weight in genre_weight.items():
        positions = ready["genres"][genre]
        genre_score[positions] = np.maximum(genre_score[positions], weight / top)
    same_artist = np.isin(ready["main"], list(set(ready["main"][seed_pos])))

    score = 1.2 * genre_score + 0.5 * same_artist + 1.0 * closeness + 0.6 * ready["popularity"]
    score[np.isin(ready["song"], list(set(ready["song"][seed_pos])))] = -np.inf  # 手がかりの曲そのものは出さない
    best = np.argpartition(-score, min(count * 20, len(score) - 1))[:count * 20]
    best = best[np.lexsort((-ready["popularity"][best], -score[best]))]
    best = best[np.isfinite(score[best])]
    picked = tracks.iloc[best].assign(_main=ready["main"][best])
    picked = picked.drop_duplicates(["_title", "_artist"])
    picked = picked.loc[picked.groupby("_main", sort=False).cumcount() < PER_ARTIST].head(count)
    if len(picked) < count:
        picked = pd.concat([picked, popular(tracks, count - len(picked), [*picked.track_id, *weights])])
    return picked.drop(columns="_main"), True


def reason(entries: list[dict]) -> str:
    """おすすめの理由として見せる、いちばん新しい履歴の言葉。"""
    for row in reversed(entries):
        if row.get("text"):
            return row["text"]
    return ""
