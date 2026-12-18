"""ホームの「ジャンルから探す」：すべてのジャンルを、主要なものから順に横に並べる。"""
import re
from zlib import crc32

# 最初に見えるように先頭へ並べる主要ジャンル（残りはアルファベット順で後ろに続く）
MAJOR = ["j-pop", "rock", "pop", "anime", "j-rock", "hip-hop", "k-pop", "jazz", "electronic", "chill",
         "dance", "edm", "r-n-b", "classical", "acoustic", "indie", "metal", "soul"]
# そのまま大文字・小文字をそろえるだけでは読みにくい名前
TITLES = {"r-n-b": "R&B", "edm": "EDM", "idm": "IDM", "mpb": "MPB", "rock-n-roll": "Rock'n'Roll",
          "drum-and-bass": "Drum & Bass", "show-tunes": "Show Tunes", "world-music": "World Music",
          "singer-songwriter": "Singer-Songwriter", "new-age": "New Age", "pop-film": "Pop Film"}


def _covers():
    from music_app.studio import COVERS  # studio が discover を読み込むため、ここで読む
    return {genre: (i, title) for i, (genre, title, *_) in enumerate(COVERS)}


def genre_order(genres) -> list[str]:
    genres = {str(g) for g in genres if str(g).strip()}
    return [g for g in MAJOR if g in genres] + sorted(genres - set(MAJOR))


def genre_title(genre: str) -> str:
    if genre in _covers():
        return _covers()[genre][1]
    if genre in TITLES:
        return TITLES[genre]
    return "-".join(part[:1].upper() + part[1:] for part in genre.split("-"))


def cover_key(genre: str) -> str:
    """ボタンのキー。絵のある5ジャンルは、これまでどおり cover0〜cover4（studio.skin の絵を使う）。"""
    covers = _covers()
    if genre in covers:
        return f"cover{covers[genre][0]}"
    return "genre_" + re.sub(r"[^a-z0-9]", "_", genre.casefold())


def genre_css(genres) -> str:
    """絵のないジャンルには、名前から決めた色のグラデーションを付ける（同じジャンルはいつも同じ色）。"""
    rules = []
    for genre in genres:
        key = cover_key(genre)
        if key.startswith("cover"):
            continue
        hue = crc32(genre.encode()) % 360
        rules.append(
            f'.st-key-{key} button{{background-image:linear-gradient(12deg,#080910c9,transparent 66%),'
            f'radial-gradient(circle at 82% 28%,hsl({(hue + 40) % 360} 85% 72% / .85) 0 14%,transparent 15%),'
            f'repeating-radial-gradient(circle at 82% 28%,transparent 0 9px,hsl({hue} 70% 80% / .12) 10px 11px),'
            f'linear-gradient(115deg,hsl({hue} 55% 22%),hsl({(hue + 30) % 360} 70% 48%))!important}}')
    return "".join(rules)
