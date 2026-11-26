"""Shared Streamlit helpers: caching, a concurrency guard and maps."""
import threading

import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st

from evcore import data, paper
from evcore.model import Params, solve_county

BLUE, ORANGE, GREY = [0, 90, 181], [220, 100, 0], [90, 90, 90]


@st.cache_resource
def solver_slots():
    """At most two solves at once, so simultaneous visitors cannot exhaust memory or CPU."""
    return threading.BoundedSemaphore(2)


@st.cache_data
def counties():
    return data.counties()


@st.cache_data
def meta():
    return data.meta()


@st.cache_data
def national_summary():
    return data.national_summary().merge(counties(), on="fips")


@st.cache_data(max_entries=20)
def county_inputs(fips):
    return data.county_centers(fips), data.county_chargers(fips)


@st.cache_data(max_entries=40, show_spinner="Placing charging sites…")
def run_county(fips, params: Params):
    c, e = county_inputs(fips)
    with solver_slots():
        return solve_county(c.lat, c.lon, c["pop"], params, e.lat, e.lon, e.ports)


@st.cache_data(max_entries=30, show_spinner="Running the optimiser…")
def run_paper(plat, plon, demand, n, beta, starts, use_g2):
    with solver_slots():
        return paper.solve(plat, plon, demand, n, beta=beta, starts=starts, use_g2=use_g2)


def dots(frame, color, radius, min_px=2, max_px=30, opacity=0.8):
    return pdk.Layer(
        "ScatterplotLayer", data=frame, get_position="[lon, lat]", get_fill_color=color,
        get_radius=radius, radius_min_pixels=min_px, radius_max_pixels=max_px,
        opacity=opacity, pickable=True,
    )


def show_map(layers, lat, lon, zoom=None, height=560):
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    ref = np.degrees(np.angle(np.exp(1j * np.radians(lon)).mean()))     # antimeridian safe
    off = (lon - ref + 180) % 360 - 180
    if zoom is None:
        span = max(np.ptp(off), np.ptp(lat) * 1.5, 0.05)
        zoom = float(np.clip(np.log2(360 / span) - 0.3, 2, 12.5))
    view = pdk.ViewState(latitude=float((lat.max() + lat.min()) / 2),
                         longitude=float(ref + (off.max() + off.min()) / 2), zoom=zoom)
    st.pydeck_chart(pdk.Deck(layers=layers, initial_view_state=view, map_style=None,
                             tooltip={"text": "{label}"}), height=height)


def maps_link(lat: pd.Series, lon: pd.Series):
    return [f"https://www.google.com/maps?q={a:.6f},{b:.6f}" for a, b in zip(lat, lon)]
