"""小さな補足説明を、薄いグレーの文ではなく、「？」マークにマウスを乗せると出るツールチップにする。"""
import streamlit as st


def tip(text: str | list[str], label: str = "補足"):
    if isinstance(text, list):
        text = "\n".join(f"- {item}" for item in text)
    st.caption(label, help=text)
