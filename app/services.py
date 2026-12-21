
"""
CinemaScope API Services

Services:
1. Endpnt IMDb Public Data API
2. IranRouter OpenAI-compatible Chat API

Python 3.10+
"""

import os
import re

from pathlib import Path
from urllib.parse import urlparse

import httpx as requests


ENDPNT_BASE = (
    "https://api.routexapi.com/imdb-public-data-api"
)


# ==========================================
# ERRORS
# ==========================================

class ServiceError(Exception):

    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


# ==========================================
# READ API SETTINGS
# ==========================================

def config_value(key, secrets=None, default=""):
    """Read server-side environment and project .env (never browser inputs)."""
    from dotenv import dotenv_values
    settings = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
    return str(os.environ.get(key) or settings.get(key) or default).strip()


# ==========================================
# HTTP REQUEST HANDLER
# ==========================================

def request_json(
    url,
    *,
    headers=None,
    params=None,
    payload=None,
    timeout=25,
):
    """
    Send GET or POST request.
    Handle HTTP and connection errors.
    """

    method = (
        "POST"
        if payload is not None
        else "GET"
    )

    try:
        response = requests.request(
            method=method,
            url=url,
            headers=headers,
            params=params,
            json=payload,
            timeout=timeout,
        )

    except ImportError as exc:
        raise ServiceError("وابستگی ارتباط شبکه نصب نشده است؛ تنظیمات پراکسی را بررسی کنید.") from exc

    except requests.TimeoutException as exc:
        raise ServiceError(
            "زمان پاسخ‌گویی سرور تمام شد."
        ) from exc

    except requests.RequestError as exc:
        raise ServiceError(
            "ارتباط با سرور برقرار نشد: "
            + type(exc).__name__
        ) from exc

    if not response.is_success:

        errors = {
            400: "ساختار درخواست نامعتبر است.",
            401: "کلید API پذیرفته نشد.",
            402: "موجودی حساب کافی نیست.",
            403: "دسترسی به سرویس مجاز نیست.",
            404: "مسیر API یا مدل پیدا نشد.",
            422: "پارامترهای درخواست نادرست‌اند.",
            429: "محدودیت درخواست یا سهمیه.",
            500: "خطای داخلی سرور.",
            502: "خطای درگاه سرویس.",
            503: "سرویس موقتاً در دسترس نیست.",
        }

        message = errors.get(
            response.status_code,
            "سرور خطا برگرداند.",
        )

        raise ServiceError(
            f"HTTP {response.status_code}: {message}",
            code=response.status_code,
        )

    try:
        return response.json()

    except ValueError as exc:
        raise ServiceError(
            "پاسخ سرور JSON معتبر نیست."
        ) from exc


# ==========================================
# ENDPNT IMDb API
# ==========================================

def endpnt_get(api_key, path, params=None):

    if not api_key or not api_key.strip():
        raise ServiceError(
            "کلید ENDPNT_API_KEY تنظیم نشده است."
        )

    if (
        not path.startswith("/")
        or path.startswith("//")
    ):
        raise ServiceError(
            "مسیر Endpnt معتبر نیست."
        )

    return request_json(
        ENDPNT_BASE + path,
        headers={
            "x-api-key": api_key.strip(),
            "Accept": "application/json",
        },
        params=params,
    )


def title_details(api_key, imdb_id):
    """
    Fetch movie by IMDb ID.
    Example: tt0133093
    """

    imdb_id = str(imdb_id).strip()

    if not re.fullmatch(
        r"tt\d{5,12}",
        imdb_id,
    ):
        raise ServiceError(
            "شناسه IMDb نادرست است."
        )

    return endpnt_get(
        api_key,
        f"/titles/{imdb_id}",
    )


def search_titles(api_key, query):
    """
    Search for movies by title.
    """

    query = str(query or "").strip()

    if not query:
        return {
            "data": {
                "results": []
            }
        }

    return endpnt_get(
        api_key,
        "/search",
        params={
            "q": query,
            "type": "title",
        },
    )


# ==========================================
# EXTRACT SEARCH RESULTS
# ==========================================

def entries(obj):
    """
    Extract results from different
    response structures.
    """

    if isinstance(obj, list):
        return obj

    if not isinstance(obj, dict):
        return []

    for field in (
        "results",
        "items",
        "titles",
        "searchResults",
        "entries",
        "data",
        "result",
    ):

        value = obj.get(field)

        if isinstance(value, list):
            return value

        if isinstance(value, dict):
            found = entries(value)

            if found:
                return found

    return []


# ==========================================
# READ NESTED JSON VALUES
# ==========================================

def deep_get(obj, *paths):

    for path in paths:

        current = obj

        for part in path.split("."):

            if not isinstance(current, dict):
                current = None
                break

            current = current.get(part)

        if current is not None and current != "":
            return current

    return None


def text_value(value):

    if isinstance(value, str):
        return value

    if isinstance(value, (int, float)):
        return str(value)

    if isinstance(value, dict):
        return text_value(
            deep_get(
                value,
                "text",
                "plainText",
                "name",
                "value",
            )
        )

    return ""


# ==========================================
# NORMALIZE IMDb MOVIE
# ==========================================

def normalized_movie(raw):
    """
    Convert Endpnt response to a
    consistent CinemaScope movie object.
    """

    if not isinstance(raw, dict):
        return {}

    # Endpnt usually wraps movie data in
    # a 'data' dictionary.

    for _ in range(3):

        for field in (
            "data",
            "result",
            "movie",
        ):

            value = raw.get(field)

            if isinstance(value, dict):
                raw = value
                break

        else:
            break

    title = text_value(
        deep_get(
            raw,
            "title",
            "primaryTitle",
            "titleText.text",
            "name",
        )
    )

    imdb_id = deep_get(
        raw,
        "id",
        "imdb_id",
        "imdbId",
        "tconst",
        "titleId",
    )

    if isinstance(imdb_id, dict):
        imdb_id = imdb_id.get("id")

    if not (
        isinstance(imdb_id, str)
        and re.fullmatch(
            r"tt\d{5,12}",
            imdb_id,
        )
    ):
        imdb_id = None

    # POSTER
    poster = deep_get(
        raw,
        "poster.url",
        "poster",
        "primaryImage.url",
        "primaryImage",
        "image.url",
        "image",
        "imageUrl",
    )

    if isinstance(poster, dict):
        poster = deep_get(
            poster,
            "url",
            "src",
        )

    if not (
        isinstance(poster, str)
        and poster.startswith("https://")
    ):
        poster = None

    # RATING
    rating = deep_get(
        raw,
        "rating",
        "ratings.rating",
        "ratings.aggregateRating",
        "imdbRating",
        "aggregateRating",
    )

    if isinstance(rating, dict):
        rating = deep_get(
            rating,
            "rating",
            "aggregateRating",
            "value",
        )

    # GENRES
    genres = deep_get(
        raw,
        "genres",
        "genre",
        "genres.genres",
    ) or []

    if isinstance(genres, dict):
        genres = genres.get(
            "genres",
            [],
        )

    if isinstance(genres, list):

        genres = ", ".join(
            filter(
                None,
                (text_value(g) for g in genres),
            )
        )

    if not isinstance(genres, str):
        genres = ""

    # STORY
    plot = text_value(
        deep_get(
            raw,
            "plot",
            "plotText.plainText",
            "description",
            "overview",
            "summary",
            "synopsis",
        )
    )

    # RELEASE YEAR
    year = deep_get(
        raw,
        "year",
        "releaseYear.year",
        "startYear",
    )

    if isinstance(year, dict):
        year = year.get("year")

    return {
        "id": imdb_id,
        "title": title or "بدون عنوان",
        "year": year,
        "poster": poster,
        "rating": rating,
        "plot": plot,
        "genres": genres,
    }


def imdb_id_from_url(url):
    """
    Extract IMDb ID from movie URL.
    """

    match = re.search(
        r"tt\d{5,12}",
        str(url),
    )

    return (
        match.group(0)
        if match
        else None
    )


# ==========================================
# IRANROUTER AI API
# ==========================================

def ai_chat(
    api_key,
    base_url,
    model,
    messages,
):
    """
    OpenAI-compatible Chat Completions.
    """

    if not api_key or not api_key.strip():
        raise ServiceError(
            "کلید هوش مصنوعی خالی است."
        )

    if (
        not model
        or not model.strip()
        or "نام واقعی مدل" in model
    ):
        raise ServiceError(
            "شناسه مدل واقعی را از پنل AI وارد کن."
        )

    base_url = (
        base_url or ""
    ).strip().rstrip("/")

    parsed = urlparse(base_url)

    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or parsed.username
        or parsed.password
    ):
        raise ServiceError(
            "AI Base URL معتبر نیست."
        )

    if base_url.endswith(
        "/chat/completions"
    ):
        url = base_url
    else:
        url = (
            base_url
            + "/chat/completions"
        )

    response = request_json(
        url,
        headers={
            "Authorization": (
                "Bearer " + api_key.strip()
            ),
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        payload={
            "model": model.strip(),
            "messages": messages,
        },
        timeout=60,
    )

    try:
        content = (
            response["choices"][0]
            ["message"]["content"]
        )

        if not isinstance(content, str):
            raise TypeError

        return content

    except (
        KeyError,
        IndexError,
        TypeError,
    ) as exc:
        raise ServiceError(
            "پاسخ AI با فرمت Chat Completions "
            "سازگار نیست."
        ) from exc
