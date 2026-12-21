
"""TMDB movie artwork and metadata service."""

from __future__ import annotations

import os
import re

import requests
import streamlit as st

API_ROOT = "https://api.themoviedb.org/3"
IMAGE_ROOT = "https://image.tmdb.org/t/p"


def credentials():
    """Read API credentials from Streamlit secrets."""

    try:
        token = str(
            st.secrets.get(
                "TMDB_READ_TOKEN",
                "",
            )
        ).strip()

        key = str(
            st.secrets.get(
                "TMDB_API_KEY",
                "",
            )
        ).strip()

    except (FileNotFoundError, KeyError):
        token = ""
        key = ""

    return (
        token or os.environ.get(
            "TMDB_READ_TOKEN", ""
        ).strip(),
        key or os.environ.get(
            "TMDB_API_KEY", ""
        ).strip(),
    )


def enabled():
    """Return True when TMDB credentials exist."""

    return any(credentials())


@st.cache_data(
    ttl=86400,
    show_spinner=False,
    max_entries=3000,
)
def movie_art(
    title: str,
    year: int | None,
    token: str,
    key: str,
) -> dict:
    """Find a movie on TMDB by title and year."""

    clean = re.sub(
        r"\s*\(\d{4}\)\s*$",
        "",
        title,
    ).strip()

    if not clean or not (token or key):
        return {}

    try:
        params = {
            "query": clean,
            "include_adult": "false",
            "language": "en-US",
        }

        if key and not token:
            params["api_key"] = key

        if token:
            headers = {
                "Authorization": f"Bearer {token}"
            }
        else:
            headers = {}

        response = requests.get(
            f"{API_ROOT}/search/movie",
            params=params,
            headers=headers,
            timeout=6,
        )

        response.raise_for_status()

        items = response.json().get(
            "results",
            [],
        )

        if not items:
            return {}

        def rank(item):
            release_year = int(
                item.get(
                    "release_date",
                    "0000",
                )[:4] or 0
            )

            name = (
                item.get("title") or ""
            ).casefold()

            original = (
                item.get("original_title") or ""
            ).casefold()

            match = clean.casefold() in (
                name,
                original,
            )

            if year and release_year:
                gap = abs(
                    release_year - year
                )
            else:
                gap = 10

            if gap == 0:
                year_rank = 0
            elif gap == 1:
                year_rank = 1
            else:
                year_rank = 2

            return (
                0 if match else 1,
                year_rank,
                gap,
                -item.get("vote_count", 0),
            )

        best = min(
            items,
            key=rank,
        )

        if year and best.get("release_date"):
            best_year = int(
                best["release_date"][:4]
            )

            if abs(best_year - year) > 1:
                return {}

        possible_titles = {
            (
                best.get("title") or ""
            ).casefold(),
            (
                best.get("original_title") or ""
            ).casefold(),
        }

        if clean.casefold() not in possible_titles:
            return {}

        poster = None
        backdrop = None

        if best.get("poster_path"):
            poster = (
                f"{IMAGE_ROOT}/w500"
                f"{best['poster_path']}"
            )

        if best.get("backdrop_path"):
            backdrop = (
                f"{IMAGE_ROOT}/w1280"
                f"{best['backdrop_path']}"
            )

        return {
            "poster": poster,
            "backdrop": backdrop,
            "overview": best.get(
                "overview"
            ) or "",
            "tmdb_id": best.get("id"),
            "tmdb_rating": best.get(
                "vote_average"
            ),
            "release_date": best.get(
                "release_date"
            ),
        }

    except (
        requests.RequestException,
        ValueError,
        KeyError,
        TypeError,
    ):
        return {}


def artwork(movie):
    """Get artwork using a MovieLens movie row."""

    token, key = credentials()

    year_value = movie.get("year")

    try:
        if (
            year_value is not None
            and str(year_value) not in (
                "<NA>",
                "nan",
            )
        ):
            year = int(year_value)
        else:
            year = None

    except (ValueError, TypeError):
        year = None

    return movie_art(
        str(movie["clean_title"]),
        year,
        token,
        key,
    )
