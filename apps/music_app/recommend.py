"""ホームの「おすすめ曲」：検索履歴（検索した言葉・選んだ曲）から、好みに近い曲を選ぶ。
履歴がないときは、人気の曲を並べる。"""
import numpy as np
import pandas as pd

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


def recommend(tracks: pd.DataFrame, entries: list[dict], matrix: np.ndarray | None = None,
              count=COUNT) -> tuple[pd.DataFrame, bool]:
    """おすすめ曲を count 曲返す。2つ目の値は、履歴をもとに選んだかどうか。
    matrix は4特徴を標準化した行列（tracks と同じ並び）。手がかりの曲の平均に近い曲ほど上に来る。
    同じジャンル・同じアーティストの曲、人気の曲も少し上げる。"""
    weights = seeds(tracks, entries)
    if not weights:
        return popular(tracks, count), False
    positions = pd.Series(np.arange(len(tracks)), index=tracks.track_id.to_numpy())
    positions = positions[~positions.index.duplicated()]
    seed_pos = positions.loc[list(weights)].to_numpy()
    seed_w = np.array(list(weights.values()))
    seed_rows = tracks.iloc[seed_pos]

    if matrix is None:
        from music_app.similar import standardized_matrix
        matrix = standardized_matrix(tracks)
    center = (matrix[seed_pos] * seed_w[:, None]).sum(axis=0) / seed_w.sum()
    closeness = 1 / (1 + np.linalg.norm(matrix - center, axis=1))

    genre_weight: dict[str, float] = {}
    for genres, weight in zip(seed_rows.genres, seed_w):
        for genre in str(genres).split(" / "):
            if genre != "未登録":
                genre_weight[genre] = genre_weight.get(genre, 0) + weight
    top = max(genre_weight.values(), default=1)
    genre_score = tracks.genres.map(
        lambda value: max((genre_weight.get(g, 0) for g in str(value).split(" / ")), default=0) / top).to_numpy()
    artists = set(seed_rows.artists.map(main_artist))
    main = tracks.artists.map(main_artist)
    same_artist = main.isin(artists).to_numpy()
    popularity = tracks.popularity.fillna(0).to_numpy() / 100

    scored = tracks.assign(_score=1.2 * genre_score + 0.5 * same_artist + 1.0 * closeness + 0.6 * popularity,
                           _main=main)
    seed_songs = set(zip(seed_rows._title, seed_rows._artist))
    scored = scored.loc[[(t, a) not in seed_songs for t, a in zip(scored._title, scored._artist)]]
    scored = scored.sort_values(["_score", "popularity"], ascending=False, kind="stable")
    scored = scored.drop_duplicates(["_title", "_artist"]).head(count * 20)
    picked = scored.loc[scored.groupby("_main", sort=False).cumcount() < PER_ARTIST].head(count)
    if len(picked) < count:
        picked = pd.concat([picked, popular(tracks, count - len(picked), [*picked.track_id, *weights])])
    return picked.drop(columns=["_score", "_main"], errors="ignore"), True


def reason(entries: list[dict]) -> str:
    """おすすめの理由として見せる、いちばん新しい履歴の言葉。"""
    for row in reversed(entries):
        if row.get("text"):
            return row["text"]
    return ""
