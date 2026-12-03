"""Shared visual primitives for the ATP Surface Intelligence interface."""

import base64
from functools import lru_cache
from pathlib import Path

import streamlit as st

ASSETS = Path(__file__).resolve().parent / "assets"


@lru_cache(maxsize=1)
def _font_styles():
    faces = []
    for family, name in (("Manrope", "manrope"), ("DM Sans", "dm-sans")):
        font = (ASSETS / "fonts" / f"{name}-latin.woff2").read_bytes()
        encoded = base64.b64encode(font).decode("ascii")
        faces.append(
            f"@font-face {{ font-family: '{family}'; font-style: normal; font-weight: 200 800; "
            f"font-display: swap; src: url(data:font/woff2;base64,{encoded}) format('woff2'); }}"
        )
    return f"<style>{''.join(faces)}</style>"


def brand():
    st.html(_font_styles())
    st.html(ASSETS / "dashboard.css")
    st.html("""
        <div class="product-masthead">
          <div class="product-brand">
            <div class="product-mark" aria-hidden="true"><span></span></div>
            <span>ATP Surface Intelligence</span>
          </div>
          <div class="product-context">
            <span>2025 season</span>
            <span>January 6 · ATP Top 100</span>
          </div>
        </div>
    """)


def navigation_labels():
    st.html("""
        <div class="navigation-labels" aria-hidden="true">
          <span>Overview</span><span>Analytics</span><span>Research</span>
        </div>
    """)


def page_intro(title, description, *, eyebrow=None):
    with st.container(key="page-intro"):
        if eyebrow:
            st.caption(eyebrow)
        st.header(title)
        st.markdown(description)
