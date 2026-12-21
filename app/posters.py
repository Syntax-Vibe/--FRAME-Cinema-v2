
import os
import re
from pathlib import Path

import requests
import streamlit as st


OMDB_URL = "https://www.omdbapi.com/"


def omdb_api_key():
    """Read OMDb key from environment or secrets.toml."""

    key = os.environ.get("OMDB_API_KEY", "").strip()

    if not key:
        project_root = Path(__file__).resolve().parent.parent
        secrets_file = project_root / ".streamlit" / "secrets.toml"

        if secrets_file.is_file():
            try:
                import tomllib

                with open(secrets_file, "rb") as f:
                    config = tomllib.load(f)

                key = str(
                    config.get("OMDB_API_KEY", "")
                ).strip()

            except (OSError, ValueError, ImportError):
                pass

    if not key:
        try:
            key = str(
                st.secrets.get("OMDB_API_KEY", "")
            ).strip()
        except (FileNotFoundError, KeyError, OSError):
            pass

    invalid = {
        "",
        "your_api_key",
        "your_real_api_key",
        "your_omdb_api_key",
    }

    return "" if key.lower() in invalid else key


def check_omdb_connection(api_key):
    """Test OMDb API connection."""

    if not api_key:
        return False, "کلید OMDb پیدا نشد."

    try:
        response = requests.get(
            OMDB_URL,
            params={
                "apikey": api_key,
                "t": "Toy Story",
                "y": "1995",
            },
            timeout=12,
        )

        response.raise_for_status()
        data = response.json()

        if data.get("Response") == "True":
            return True, "اتصال به OMDb موفق بود."

        return False, data.get("Error", "خطای نامشخص OMDb")

    except requests.exceptions.Timeout:
        return False, "زمان اتصال به OMDb تمام شد."

    except requests.exceptions.RequestException as exc:
        return False, f"خطای اتصال: {type(exc).__name__}"

    except ValueError:
        return False, "پاسخ دریافتی معتبر نیست."


@st.cache_data(ttl=86400, max_entries=2500, show_spinner=False)
def search_poster(title, year=None, api_key=None):
    """Search movie poster in OMDb."""

    api_key = api_key or omdb_api_key()

    if not api_key or not title:
        return None

    title = re.sub(
        r"\s*\(\d{4}\)\s*$",
        "",
        str(title)
    ).strip()

    params = {
        "apikey": api_key,
        "t": title,
        "type": "movie",
    }

    if year is not None:
        try:
            params["y"] = str(int(year))
        except (TypeError, ValueError):
            pass

    try:
        response = requests.get(
            OMDB_URL,
            params=params,
            timeout=12,
        )

        response.raise_for_status()
        data = response.json()

        if data.get("Response") != "True":
            return None

        poster = data.get("Poster", "N/A")

        if (
            isinstance(poster, str)
            and poster.startswith(("https://", "http://"))
        ):
            return poster

        return None

    except (requests.exceptions.RequestException, ValueError):
        return None
