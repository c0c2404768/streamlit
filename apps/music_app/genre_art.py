"""ホームの「ジャンルから探す」のカードの絵（J-Pop の山と太陽、Rock の稲妻のような柄を、全ジャンルに付ける）。
絵は小さなSVGで作り、ジャンルごとに「柄」と「色」を決める。同じジャンルはいつも同じ絵になる。"""
from math import cos, pi, sin
from urllib.parse import quote
from zlib import crc32


# ---- 柄（右側に大きく描く。文字は下に重なるので、下は暗めにしておく） ----
def sun_mountain(hi, lo):
    return (f'<circle cx="176" cy="50" r="32" fill="{hi}"/><path d="M30 144L150 52 252 132V150H0" fill="{lo}" opacity=".85"/>'
            f'<path d="M0 126L80 100 140 112 240 80V150H0" fill="{lo}"/>')


def bolt(hi, lo):
    return (f'<path d="M150 72H340" transform="skewX(-22)" stroke="{lo}" stroke-width="150" stroke-dasharray="3 7"/>'
            f'<path d="M186 -6L122 78 158 72 132 146 220 42 180 51 216 -6Z" fill="{hi}"/>')


def vinyl(hi, lo):
    return f'<g transform="translate(-14 0)">{_vinyl(hi, lo)}</g>'


def _vinyl(hi, lo):
    rings = ''.join(f'<circle cx="182" cy="66" r="{r}" fill="none" stroke="{hi}" stroke-opacity=".28"/>' for r in range(26, 64, 6))
    return (f'<circle cx="182" cy="66" r="66" fill="{lo}"/>{rings}'
            f'<circle cx="182" cy="66" r="18" fill="{hi}"/><circle cx="182" cy="66" r="3" fill="{lo}"/>')


def equalizer(hi, lo):
    heights = [40, 76, 58, 104, 84, 120, 66, 94, 50, 72]
    return ''.join(f'<rect x="{112 + i * 13}" y="{144 - h}" width="9" height="{h}" rx="3" fill="{hi}" opacity="{.45 + i % 3 * .2:.2f}"/>'
                   for i, h in enumerate(heights))


def sine(hi, lo):
    return ''.join(f'<path d="M90 {70 + i * 3} C130 {10 + i * 6} 160 {130 - i * 6} 200 {70 + i * 3} S240 {20 + i * 4} 260 {70 + i * 3}" '
                   f'fill="none" stroke="{hi}" stroke-opacity="{.25 + i * .06:.2f}" stroke-width="2"/>' for i in range(10))


def keys(hi, lo):
    white = ''.join(f'<rect x="{104 + i * 18}" y="34" width="17" height="110" fill="{hi}"/>' for i in range(9))
    black = ''.join(f'<rect x="{116 + i * 18}" y="34" width="10" height="62" fill="{lo}"/>' for i in (0, 1, 3, 4, 5, 7))
    return f'<g transform="rotate(24 170 80)">{white}{black}</g>'


def mic(hi, lo):
    return (f'<g transform="rotate(-24 180 70)"><rect x="160" y="10" width="40" height="64" rx="20" fill="{hi}"/>'
            + ''.join(f'<path d="M162 {24 + i * 9}H198" stroke="{lo}" stroke-width="2" opacity=".5"/>' for i in range(5)) +
            f'<path d="M150 58a30 30 0 0 0 60 0" fill="none" stroke="{hi}" stroke-width="5"/>'
            f'<rect x="177" y="88" width="6" height="40" fill="{hi}"/><rect x="160" y="126" width="40" height="7" rx="3" fill="{hi}"/></g>')


def notes(hi, lo):
    def note(x, y, s):
        return (f'<g transform="translate({x} {y}) scale({s})"><ellipse cx="0" cy="40" rx="12" ry="9" transform="rotate(-20 0 40)" fill="{hi}"/>'
                f'<rect x="9" y="-6" width="4" height="46" fill="{hi}"/><path d="M13 -6q18 8 14 28q-4 -12 -14 -12z" fill="{hi}"/></g>')
    return note(150, 30, 1.4) + note(200, 10, 1) + note(118, 78, .7) + f'<circle cx="214" cy="96" r="5" fill="{hi}" opacity=".6"/>'


def burst(hi, lo):
    """放射線（太い点線の円で光の筋を作る）と星。"""
    star = ' '.join(f'{180 + (30 if i % 2 == 0 else 12) * cos(i * pi / 5 - pi / 2):.0f},{64 + (30 if i % 2 == 0 else 12) * sin(i * pi / 5 - pi / 2):.0f}'
                    for i in range(10))
    return (f'<circle cx="180" cy="64" r="60" fill="none" stroke="{hi}" stroke-width="110" stroke-dasharray="6 10" opacity=".3"/>'
            f'<polygon points="{star}" fill="{hi}"/>')


def heart(hi, lo):
    path = "M0 -14C0 -34 -30 -34 -30 -12C-30 6 0 24 0 32C0 24 30 6 30 -12C30 -34 0 -34 0 -14Z"
    return (f'<path d="{path}" transform="translate(184 62) scale(1.7) rotate(12)" fill="{hi}"/>'
            f'<path d="{path}" transform="translate(126 34) scale(.6) rotate(-14)" fill="{hi}" opacity=".55"/>')


def palm(hi, lo):
    leaves = ''.join(f'<path d="M190 40q{30 * cos(a):.0f} {-20 + 20 * sin(a):.0f} {60 * cos(a):.0f} {25 * sin(a) + 18:.0f}q{-30 * cos(a):.0f} -10 {-60 * cos(a):.0f} {-25 * sin(a) - 18:.0f}" fill="{lo}"/>'
                     for a in (0.2, 0.9, 2.2, 2.9, -0.5, 3.6))
    return (f'<circle cx="150" cy="54" r="30" fill="{hi}"/><path d="M188 40q-14 50 4 110h10q-14 -56 -6 -110z" fill="{lo}"/>{leaves}'
            f'<path d="M0 128q60 -12 120 0t130 -4V150H0z" fill="{lo}" opacity=".7"/>')


def moon(hi, lo):
    stars = ''.join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{hi}" opacity=".8"/>' for x, y, r in
                    [(120, 26, 2), (140, 70, 1.5), (226, 30, 2), (214, 104, 1.5), (110, 96, 1.2), (236, 74, 1.2), (156, 18, 1.2)])
    return f'<circle cx="184" cy="60" r="36" fill="{hi}"/><circle cx="200" cy="48" r="32" fill="{lo}"/>{stars}'


def skyline(hi, lo):
    blocks = [(100, 70), (120, 44), (146, 86), (164, 30), (190, 62), (212, 48), (232, 80)]
    city = ''.join(f'<rect x="{x}" y="{y}" width="22" height="{150 - y}"/>' for x, y in blocks)
    windows = ''.join(f'<path d="M{x + 11} {y + 8}V{150}" stroke-dasharray="5 7"/>' for x, y in blocks)
    return (f'<circle cx="200" cy="36" r="22" fill="{hi}" opacity=".6"/><g fill="{lo}">{city}</g>'
            f'<g stroke="{hi}" stroke-width="10" opacity=".55" stroke-dasharray="5 7">{windows}</g>'
            f'<g stroke="{lo}" stroke-width="2">' + ''.join(f'<path d="M{x + 11} {y}V150"/>' for x, y in blocks) + '</g>')


def flame(hi, lo):
    return (f'<path d="M180 144C120 144 120 92 150 64C150 86 162 92 170 90C160 60 178 26 204 8C196 44 236 66 232 104C230 128 212 144 180 144Z" fill="{hi}"/>'
            f'<path d="M184 144C160 144 154 120 170 102C172 114 180 116 184 114C180 98 192 84 204 76C202 98 220 108 214 126C210 138 198 144 184 144Z" fill="{lo}"/>')


def spikes(hi, lo):
    return (''.join(f'<path d="M{90 + i * 22} 150L{101 + i * 22} {30 + (i * 37) % 60}L{112 + i * 22} 150Z" fill="{lo}"/>' for i in range(7)) +
            ''.join(f'<path d="M{100 + i * 30} 0L{112 + i * 30} {40 + (i * 23) % 40}L{124 + i * 30} 0Z" fill="{hi}" opacity=".7"/>' for i in range(5)))


def grid(hi, lo):
    lines = ''.join(f'<path d="M{180 + (x - 180) * .2:.0f} 60L{x} 150" stroke="{hi}" stroke-opacity=".5"/>' for x in range(20, 360, 24))
    rows = ''.join(f'<path d="M0 {y}H260" stroke="{hi}" stroke-opacity="{.15 + (y - 60) / 200:.2f}"/>' for y in (66, 74, 86, 102, 124))
    return (f'<circle cx="180" cy="48" r="30" fill="{hi}"/>'
            + ''.join(f'<rect x="140" y="{40 + i * 6}" width="80" height="2.5" fill="{lo}"/>' for i in range(4)) +
            f'<rect y="60" width="260" height="90" fill="{lo}"/>{lines}{rows}')


def dots(hi, lo):
    """点の輪（点線の円を重ねて、ドット柄にする）。"""
    return ''.join(f'<circle cx="182" cy="66" r="{r}" fill="none" stroke="{hi}" stroke-width="{w}" stroke-linecap="round" '
                   f'stroke-dasharray="0 {gap}"/>' for r, w, gap in [(12, 9, 12.5), (26, 8, 13.6), (40, 6.5, 12.6), (54, 5, 13.2), (68, 3.5, 12.8), (82, 2, 12.9)])


def speaker(hi, lo):
    return f'<g transform="translate(-14 0)">{_speaker(hi, lo)}</g>'


def _speaker(hi, lo):
    return (''.join(f'<circle cx="182" cy="72" r="{r}" fill="none" stroke="{hi}" stroke-width="{w}" opacity="{o}"/>'
                    for r, w, o in [(70, 1, .3), (58, 1.5, .45), (46, 2, .6)]) +
            f'<circle cx="182" cy="72" r="34" fill="{lo}"/><circle cx="182" cy="72" r="22" fill="{hi}"/><circle cx="182" cy="72" r="8" fill="{lo}"/>')


def cassette(hi, lo):
    return (f'<g transform="rotate(-10 180 70)"><rect x="118" y="26" width="124" height="80" rx="8" fill="{hi}"/>'
            f'<rect x="132" y="38" width="96" height="36" rx="4" fill="{lo}"/>'
            f'<circle cx="158" cy="56" r="11" fill="{hi}"/><circle cx="202" cy="56" r="11" fill="{hi}"/>'
            f'<circle cx="158" cy="56" r="4" fill="{lo}"/><circle cx="202" cy="56" r="4" fill="{lo}"/>'
            f'<path d="M146 106L154 88H206L214 106" fill="{lo}"/></g>')


def headphones(hi, lo):
    return f'<g transform="translate(-14 0)">{_headphones(hi, lo)}</g>'


def _headphones(hi, lo):
    return (f'<path d="M134 96V74a46 46 0 0 1 92 0V96" fill="none" stroke="{hi}" stroke-width="9"/>'
            f'<rect x="122" y="80" width="26" height="46" rx="10" fill="{hi}"/><rect x="212" y="80" width="26" height="46" rx="10" fill="{hi}"/>'
            f'<rect x="128" y="88" width="14" height="30" rx="6" fill="{lo}"/><rect x="218" y="88" width="14" height="30" rx="6" fill="{lo}"/>')


def globe(hi, lo):
    return f'<g transform="translate(-14 0)">{_globe(hi, lo)}</g>'


def _globe(hi, lo):
    return (f'<circle cx="182" cy="70" r="54" fill="{lo}" stroke="{hi}" stroke-width="3"/>'
            + ''.join(f'<ellipse cx="182" cy="70" rx="{rx}" ry="54" fill="none" stroke="{hi}" stroke-opacity=".6"/>' for rx in (18, 38)) +
            ''.join(f'<path d="M{182 - w} {70 + d}H{182 + w}" stroke="{hi}" stroke-opacity=".6"/>' for d, w in [(-36, 40), (-12, 52), (12, 52), (36, 40)]) +
            f'<path d="M128 70H236" stroke="{hi}" stroke-opacity=".6"/>')


def flower(hi, lo):
    petals = ''.join(f'<ellipse cx="180" cy="42" rx="14" ry="26" transform="rotate({a} 180 68)"/>' for a in range(0, 360, 45))
    small = ''.join(f'<ellipse cx="124" cy="36" rx="6" ry="12" transform="rotate({a} 124 48)"/>' for a in range(0, 360, 60))
    return f'<g fill="{hi}" opacity=".9">{petals}</g><circle cx="180" cy="68" r="14" fill="{lo}"/><g fill="{hi}" opacity=".5">{small}</g>'


def cloud(hi, lo):
    def puff(x, y, s, o):
        return (f'<g transform="translate({x} {y}) scale({s})" opacity="{o}"><circle cx="0" cy="0" r="22" fill="{hi}"/>'
                f'<circle cx="26" cy="-10" r="28" fill="{hi}"/><circle cx="54" cy="2" r="20" fill="{hi}"/><rect x="0" y="0" width="54" height="22" fill="{hi}"/></g>')
    return f'<circle cx="214" cy="34" r="20" fill="{hi}" opacity=".9"/>' + puff(126, 80, 1.3, .95) + puff(170, 40, .7, .55)


def sparkle(hi, lo):
    def star(x, y, s, o):
        return f'<path d="M{x} {y - s}Q{x + s * .15} {y - s * .15} {x + s} {y}Q{x + s * .15} {y + s * .15} {x} {y + s}Q{x - s * .15} {y + s * .15} {x - s} {y}Q{x - s * .15} {y - s * .15} {x} {y - s}Z" fill="{hi}" opacity="{o}"/>'
    return star(182, 62, 44, 1) + star(126, 30, 16, .7) + star(228, 112, 14, .7) + star(222, 22, 9, .6) + star(138, 112, 8, .5)


def drum(hi, lo):
    return (f'<ellipse cx="180" cy="104" rx="56" ry="16" fill="{lo}"/><rect x="124" y="58" width="112" height="46" fill="{hi}"/>'
            f'<ellipse cx="180" cy="58" rx="56" ry="16" fill="{lo}" stroke="{hi}" stroke-width="3"/>'
            + ''.join(f'<path d="M{130 + i * 20} 62L{140 + i * 20} 112" stroke="{lo}" stroke-width="2"/>' for i in range(5)) +
            f'<path d="M140 18L176 54M226 14L190 54" stroke="{hi}" stroke-width="5" stroke-linecap="round"/>')


def rays(hi, lo):
    return ''.join(f'<path d="M180 150L{180 + 200 * cos(a):.0f} {150 - 200 * sin(a):.0f}L{180 + 200 * cos(a + .09):.0f} {150 - 200 * sin(a + .09):.0f}Z" fill="{hi}" opacity=".35"/>'
                   for a in (0.5 + i * 0.22 for i in range(10))) + f'<circle cx="180" cy="150" r="40" fill="{hi}"/>'


def balloons(hi, lo):
    return f'<g transform="translate(-14 0)">{_balloons(hi, lo)}</g>'


def _balloons(hi, lo):
    return ''.join(f'<path d="M{x} {y + r}q-6 20 4 60" fill="none" stroke="{hi}" stroke-opacity=".7"/>'
                   f'<ellipse cx="{x}" cy="{y}" rx="{r * .85:.0f}" ry="{r}" fill="{c}"/>'
                   for x, y, r, c in [(146, 50, 24, lo), (186, 38, 28, hi), (222, 62, 20, lo)])


def cactus(hi, lo):
    return (f'<circle cx="200" cy="44" r="26" fill="{hi}" opacity=".8"/><path d="M0 128L240 112V150H0Z" fill="{lo}"/>'
            f'<path d="M150 130V48a12 12 0 0 1 24 0V130Z M150 96H134a10 10 0 0 1 -10 -10V66a8 8 0 0 1 16 0V82H150Z '
            f'M174 84H188V60a8 8 0 0 1 16 0V82a12 12 0 0 1 -12 12H174Z" fill="{lo}"/>')


def film(hi, lo):
    frames = ''.join(f'<rect x="{106 + i * 46}" y="42" width="40" height="56"/>' for i in range(3))
    holes = '<path d="M104 31H266M104 107H266" stroke-width="6" stroke-dasharray="8 8"/>'
    return (f'<g transform="rotate(-12 180 70)"><rect x="96" y="22" width="170" height="96" fill="{hi}"/>'
            f'<g fill="{lo}" stroke="{lo}" opacity=".75">{holes}{frames}</g></g>')


def waves(hi, lo):
    return ''.join(f'<path d="M0 {y}Q30 {y - 18} 60 {y}T120 {y}T180 {y}T240 {y}T300 {y}V150H0Z" fill="{c}" opacity="{o}"/>'
                   for y, c, o in [(70, hi, .35), (90, hi, .55), (110, lo, .8), (128, lo, 1)]) + f'<circle cx="190" cy="40" r="22" fill="{hi}"/>'


def guitar(hi, lo):
    return (f'<g transform="rotate(38 180 76)"><rect x="174" y="-10" width="12" height="76" fill="{lo}"/>'
            f'<rect x="170" y="-22" width="20" height="16" rx="3" fill="{lo}"/>'
            f'<path d="M180 60c-26 0 -30 18 -22 30c-14 6 -18 34 4 42c10 4 26 4 36 0c22 -8 18 -36 4 -42c8 -12 4 -30 -22 -30z" fill="{hi}"/>'
            f'<circle cx="180" cy="104" r="8" fill="{lo}"/>'
            + ''.join(f'<path d="M{177 + i * 2} -6V120" stroke="{hi}" stroke-opacity=".6" stroke-width=".7"/>' for i in range(4)) + '</g>')


def book(hi, lo):
    return (f'<path d="M180 52C160 40 132 40 112 46V124C132 118 160 118 180 130C200 118 228 118 248 124V46C228 40 200 40 180 52Z" fill="{hi}"/>'
            f'<path d="M180 52V130" stroke="{lo}" stroke-width="2"/>'
            + ''.join(f'<path d="M{122} {62 + i * 12}Q150 {56 + i * 12} 170 {64 + i * 12}M190 {64 + i * 12}Q212 {56 + i * 12} 238 {62 + i * 12}" stroke="{lo}" fill="none" stroke-opacity=".5"/>'
                      for i in range(5)))


def stripes(hi, lo):
    return ''.join(f'<path d="M{80 + i * 34} 160L{150 + i * 34} -10L{170 + i * 34} -10L{100 + i * 34} 160Z" fill="{hi if i % 2 else lo}" opacity=".75"/>'
                   for i in range(6))


MOTIFS = {f.__name__: f for f in (sun_mountain, bolt, vinyl, equalizer, sine, keys, mic, notes, burst, heart, palm, moon, skyline,
                                   flame, spikes, grid, dots, speaker, cassette, headphones, globe, flower, cloud, sparkle, drum,
                                   rays, balloons, cactus, film, waves, guitar, book, stripes)}

# ---- 色（暗い色, 明るい色, 柄の明るい色, 柄の暗い色） ----
PALETTES = {
    "pink": ("#7a2a5a", "#ff7eb0", "#ffd6e6", "#4a1838"), "red": ("#6e1f24", "#f05a46", "#ffd2a5", "#3f1216"),
    "orange": ("#8a3c14", "#ffa040", "#ffe2b0", "#4d200a"), "gold": ("#7d5512", "#f6c44f", "#fff0c2", "#43300c"),
    "green": ("#1d5a2c", "#5fd67a", "#d6ffd8", "#123a1b"), "teal": ("#0f5866", "#47d4bf", "#d4fff5", "#0d3340"),
    "blue": ("#1b3f80", "#58a6ff", "#d6e9ff", "#0f2448"), "indigo": ("#2c2870", "#7d74f0", "#e0dcff", "#191542"),
    "purple": ("#4a2272", "#b67cf4", "#efdcff", "#2a1244"), "night": ("#141a3a", "#3c4f9c", "#f3e6b0", "#0b0f24"),
    "steel": ("#24272f", "#6b7384", "#e2e6ee", "#121419"), "crimson": ("#2a0e14", "#a01c2c", "#ffb0a0", "#14070a"),
    "sky": ("#1d6a96", "#8fd8ff", "#ffffff", "#124566"), "sand": ("#6e4b2a", "#e0b27a", "#fff1da", "#40291a"),
}

# ジャンル → (柄, 色)
ART = {
    "acoustic": ("guitar", "sand"), "afrobeat": ("drum", "orange"), "alt-rock": ("bolt", "indigo"), "alternative": ("stripes", "indigo"),
    "ambient": ("sine", "teal"), "anime": ("sparkle", "pink"), "black-metal": ("spikes", "steel"), "bluegrass": ("guitar", "green"),
    "blues": ("guitar", "blue"), "brazil": ("palm", "green"), "breakbeat": ("equalizer", "orange"), "british": ("stripes", "blue"),
    "cantopop": ("skyline", "red"), "chicago-house": ("skyline", "indigo"), "children": ("balloons", "sky"), "chill": ("waves", "teal"),
    "classical": ("keys", "gold"), "club": ("speaker", "purple"), "comedy": ("burst", "gold"), "country": ("cactus", "sand"),
    "dance": ("burst", "purple"), "dancehall": ("speaker", "green"), "death-metal": ("spikes", "crimson"), "deep-house": ("sine", "indigo"),
    "detroit-techno": ("grid", "steel"), "disco": ("dots", "purple"), "disney": ("sparkle", "sky"), "drum-and-bass": ("drum", "teal"),
    "dub": ("speaker", "green"), "dubstep": ("equalizer", "purple"), "edm": ("equalizer", "blue"), "electro": ("grid", "blue"),
    "electronic": ("sine", "indigo"), "emo": ("heart", "steel"), "folk": ("guitar", "orange"), "forro": ("palm", "orange"),
    "french": ("stripes", "blue"), "funk": ("vinyl", "orange"), "garage": ("cassette", "steel"), "german": ("stripes", "gold"),
    "gospel": ("rays", "gold"), "goth": ("moon", "crimson"), "grindcore": ("spikes", "red"), "groove": ("vinyl", "purple"),
    "grunge": ("cassette", "sand"), "guitar": ("guitar", "red"), "happy": ("sparkle", "gold"), "hard-rock": ("bolt", "red"),
    "hardcore": ("flame", "red"), "hardstyle": ("bolt", "purple"), "heavy-metal": ("flame", "steel"), "hip-hop": ("mic", "gold"),
    "honky-tonk": ("keys", "sand"), "house": ("speaker", "blue"), "idm": ("dots", "teal"), "indian": ("flower", "orange"),
    "indie": ("cassette", "teal"), "indie-pop": ("cassette", "pink"), "industrial": ("grid", "crimson"), "iranian": ("flower", "teal"),
    "j-dance": ("burst", "pink"), "j-idol": ("heart", "pink"), "j-pop": ("sun_mountain", "pink"), "j-rock": ("bolt", "green"),
    "jazz": ("keys", "orange"), "k-pop": ("sparkle", "purple"), "kids": ("balloons", "gold"), "latin": ("palm", "red"),
    "latino": ("palm", "orange"), "malay": ("flower", "green"), "mandopop": ("skyline", "pink"), "metal": ("spikes", "steel"),
    "metalcore": ("flame", "crimson"), "minimal-techno": ("grid", "teal"), "mpb": ("palm", "teal"), "new-age": ("rays", "teal"),
    "opera": ("mic", "crimson"), "pagode": ("drum", "gold"), "party": ("balloons", "purple"), "piano": ("keys", "steel"),
    "pop": ("heart", "red"), "pop-film": ("film", "orange"), "power-pop": ("burst", "red"), "progressive-house": ("sine", "blue"),
    "psych-rock": ("dots", "orange"), "punk": ("bolt", "pink"), "punk-rock": ("spikes", "pink"), "r-n-b": ("mic", "purple"),
    "reggae": ("palm", "gold"), "reggaeton": ("speaker", "red"), "rock": ("bolt", "red"), "rock-n-roll": ("vinyl", "red"),
    "rockabilly": ("vinyl", "sand"), "romance": ("heart", "pink"), "sad": ("cloud", "blue"), "salsa": ("flower", "red"),
    "samba": ("drum", "green"), "sertanejo": ("cactus", "green"), "show-tunes": ("film", "gold"), "singer-songwriter": ("guitar", "teal"),
    "ska": ("stripes", "steel"), "sleep": ("moon", "night"), "songwriter": ("notes", "sand"), "soul": ("vinyl", "gold"),
    "spanish": ("flower", "gold"), "study": ("book", "sky"), "swedish": ("stripes", "sky"), "synth-pop": ("grid", "pink"),
    "tango": ("heart", "crimson"), "techno": ("grid", "purple"), "trance": ("sine", "purple"), "trip-hop": ("headphones", "indigo"),
    "turkish": ("moon", "red"), "world-music": ("globe", "teal"),
}
FALLBACK = ["notes", "headphones", "vinyl", "equalizer", "sine", "dots", "speaker", "cassette"]


def genre_art(genre: str) -> str:
    """ジャンルのカードの背景（CSS）。下地のグラデーションはCSSで描き、SVGには柄だけを入れて小さくする。
    一覧にないジャンルは、名前から柄と色を選ぶ。"""
    seed = crc32(genre.encode())
    motif, palette = ART.get(genre, (FALLBACK[seed % len(FALLBACK)], list(PALETTES)[seed % len(PALETTES)]))
    dark, light, hi, lo = PALETTES[palette]
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 144">{MOTIFS[motif](hi, lo)}</svg>'
    # 引用符を ' にそろえてから、必要な文字だけ % に置き換える（base64より小さい）
    url = "data:image/svg+xml," + quote(svg.replace('"', "'"), safe=" =:/,.-()'")
    return f'url("{url}"),linear-gradient(100deg,{dark},{light})'
