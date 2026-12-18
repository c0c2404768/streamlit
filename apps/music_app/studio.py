"""おとなりの試作画面で共有する表示部品。"""
from base64 import b64encode
from pathlib import Path
from music_app.artwork import artwork, byline, tile
from music_app.discover import launch

import streamlit as st

COVERS = [
    ("j-pop", "J-Pop", "#ad416a", "#ffae94",
     '<circle cx="174" cy="50" r="34" fill="#ffdfbd"/><path d="M32 138L158 48 260 127V170H0" fill="#813e72"/><path d="M121 75L158 48 192 74 168 65 162 73 148 64" fill="#ffd6c0"/><path d="M0 123L84 97 134 109 240 77V150H0" fill="#462654"/>'),
    ("rock", "Rock", "#74262e", "#f45e43",
     ''.join(f'<path d="M{i} 0l-63 156" stroke="#491922" stroke-width="3"/>' for i in range(116,301,9)) +
     '<path d="M184 -8L119 79 156 73 129 145 218 43 179 52 216 -8Z" fill="#ffd2a5"/>'),
    ("jazz", "Jazz", "#9d561b", "#ffbc51",
     '<circle cx="181" cy="82" r="69" fill="#fbd684"/><g transform="rotate(29 160 80)">' +
     ''.join(f'<rect x="{104+i*18}" y="37" width="17" height="108" fill="#ffebbe"/>' +
             (f'<rect x="{116+i*18}" y="37" width="10" height="61" fill="#38241e"/>' if i in (0,1,3,4,5,7) else '') for i in range(9))+'</g>'),
    ("electronic", "Electronic", "#392674", "#8860ee",
     ''.join(f'<ellipse cx="{175+i*1.5}" cy="{66+i*3}" rx="72" ry="{18+i}" transform="rotate(-36 175 66)" stroke="#d2baff" stroke-width="1.6" fill="none"/>' for i in range(18))),
    ("chill", "Chill", "#105e6e", "#4bd9bf",
     '<circle cx="174" cy="52" r="33" fill="#ffebb4"/>' +
     ''.join(f'<path d="M0 {i} Q55 {i-24} 129 {i} T260 {i-12} V156H0" fill="{color}"/>' for i,color in [(76,"#42b1b0"),(90,"#248493"),(105,"#195269"),(120,"#13334b")])),
]


def art(index):
    _, _, a, b, shapes = COVERS[index]
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 144">
    <defs><linearGradient id="g" x2="1" y2=".2">
    <stop stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient></defs>
    <rect width="240" height="144" fill="url(#g)"/>{shapes}</svg>"""
    return "data:image/svg+xml;base64," + b64encode(svg.encode()).decode()


def skin():
    css = Path(__file__).with_name("studio.css").read_text(encoding="utf8")
    for i in range(len(COVERS)):
        css += f'.st-key-cover{i} button {{background-image:linear-gradient(12deg,#080910c9,transparent 66%),url("{art(i)}")!important;}}'
    css += Path(__file__).with_name("listening.css").read_text(encoding="utf8")
    st.html("<style>" + css + "</style>")


def sidebar(pages):
    with st.sidebar:
        st.html('<div class="brand"><i></i>おとなり</div>')
        for caption, indexes in [("見つける", [0, 1, 2, 6]), ("音を比べる", [4, 5, 3, 7])]:
            with st.container(gap="xxsmall"):
                st.html(f'<div class="navlabel">{caption}</div>')
                for i in indexes:
                    st.page_link(pages[i], label="人気度比較" if i == 3 else pages[i].title, width="stretch")
        return st.empty()


def current(slot):
    track = st.session_state.get("selected_track")
    if track:
        slot.html('<div class="navlabel">基準曲</div>' + tile(track, artwork([track["track_id"]])) + byline())
    else:
        slot.empty()
