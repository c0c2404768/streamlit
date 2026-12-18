"""小さな補足説明を、薄いグレーの文ではなく、「？」マークにマウスを乗せると出るツールチップにする。"""
import streamlit as st


def tip(text: str, label: str = "補足"):
    st.caption(label, help=text)
