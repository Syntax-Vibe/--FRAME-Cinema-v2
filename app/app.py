
"""
CinemaScope - Netflix Inspired Streamlit App

MovieLens + Endpnt IMDb + IranRouter AI
"""

import base64
import json
import math
import re
import sys

from html import escape
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd
import streamlit as st


APP_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(APP_DIR))


from recommender import (
    GENRES,
    load_catalog,
    filter_movies,
    build_similarity,
    collaborative_recommendations,
)

from services import (
    ServiceError,
    config_value,
    title_details,
    search_titles,
    normalized_movie,
    entries,
    imdb_id_from_url,
    ai_chat,
)


# ==========================================
# PAGE CONFIG
# ==========================================

st.set_page_config(
    page_title="Frame | قاب سینما",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ==========================================
# NETFLIX CSS
# ==========================================

st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;500;700;900&display=swap');
html, body, .stApp, [data-testid="stSidebar"] {font-family: Vazirmatn,Tahoma,sans-serif; color:#f4f1e9;}
.stApp {background: radial-gradient(ellipse at top right,#19283a 0%,#0a101a 48%,#080c13 100%);}
[data-testid="stHeader"] {background:transparent;}
[data-testid="stSidebar"] {background:#101a28; border-right:1px solid #28384a;}
.block-container {max-width:1440px;padding-top:3.5rem;}
.hero {direction:rtl; position:relative; isolation:isolate; overflow:hidden; min-height:360px; display:flex; flex-direction:column; justify-content:center; padding:48px; border:1px solid #394655; border-radius:24px; margin-bottom:26px; background:#142235; box-shadow:0 22px 60px #0005;}
.hero-art {position:absolute;inset:0;z-index:-2;background-size:cover;background-position:center;}
.hero:after {content:'';position:absolute;inset:0;z-index:-1;background:linear-gradient(270deg,#080e19f5 5%,#080e19d9 38%,#080e1933 100%);}
.hero h1 {font-size:clamp(32px,5vw,65px);font-weight:900;color:#fff;margin:12px 0;}
.hero p {max-width:550px;line-height:2;color:#e0e5eb;font-size:17px;}
.kicker {color:#e8bd77;letter-spacing:3px;font-weight:700;}
.hero-note {color:#c8d1dd;font-size:12px;margin-top:18px;}
.poster {width:100%;aspect-ratio:2/3;background:linear-gradient(145deg,#24354b,#111b29);border-radius:12px;overflow:hidden;display:flex;align-items:center;justify-content:center;font-size:48px;}
.poster img {height:100%;width:100%;object-fit:cover;transition:transform .25s;}
.film-card {border:1px solid #2b394a;background:#121d2b;border-radius:16px;padding:10px;transition:transform .2s,border-color .2s;}
.film-card:hover {transform:translateY(-3px);border-color:#e8bd77;}
.film-card:hover img {transform:scale(1.04);}
.film-name {direction:ltr;text-align:left;font-size:14px;font-weight:800;min-height:45px;margin-top:8px;line-height:1.5;}
.film-meta {direction:ltr;text-align:left;color:#e8bd77;font-size:12px;min-height:21px;}
.story {direction:rtl;line-height:2.1;background:#142031;border:1px solid #334359;border-radius:14px;padding:20px;}
.stButton button {border-radius:12px;min-height:42px;}
.stButton button[kind="primary"] {background:#e8bd77;color:#111827;border-color:#e8bd77;font-weight:700;}
[data-baseweb="tab-list"] {gap:12px;flex-wrap:wrap;}
[data-baseweb="tab"] {padding:12px 16px;font-weight:700;}
@media(max-width:700px){.hero{padding:24px;min-height:310px}.hero:after{background:#080e19b8}.block-container{padding-top:2rem;}}
</style>
""",
    unsafe_allow_html=True,
)


# ==========================================
# CACHE
# ==========================================

@st.cache_data(show_spinner=False)
def catalog():
    return load_catalog()


@st.cache_resource(show_spinner=False)
def rec_model():
    return build_similarity(
        catalog()[1]
    )


@st.cache_data(
    ttl=86400,
    show_spinner=False,
)
def cached_details(key, imdb_id):

    raw = title_details(
        key,
        imdb_id,
    )

    return normalized_movie(raw)


@st.cache_data(
    ttl=86400,
    show_spinner=False,
)
def cached_search(key, query):

    raw = search_titles(
        key,
        query,
    )

    return [
        normalized_movie(item)
        for item in entries(raw)
    ]


movies, ratings = catalog()


# ==========================================
# HELPERS
# ==========================================

def meaningful(value):

    if value is None:
        return False

    if isinstance(value, str):
        return (
            bool(value.strip())
            and value.strip().lower()
            not in (
                "n/a",
                "none",
                "nan",
            )
        )

    try:
        return bool(pd.notna(value))

    except (ValueError, TypeError):
        return bool(value)


def original_title(title):
    """
    MovieLens:
    Matrix, The -> The Matrix
    """

    title = str(title).strip()

    match = re.match(
        r"^(.*),\s*(The|A|An)$",
        title,
        flags=re.I,
    )

    if match:
        return (
            f"{match.group(2)} "
            f"{match.group(1)}"
        )

    return title


def normalize_title(title):

    return re.sub(
        r"[^a-z0-9]",
        "",
        original_title(title).lower(),
    )


# ==========================================
# MOVIELENS CONVERSION
# ==========================================

def local_movie(row):

    return {
        "movie_id": int(row.movie_id),

        "id": imdb_id_from_url(
            row.imdb_url
        ),

        "title": str(row.clean_title),

        "year": (
            int(row.year)
            if pd.notna(row.year)
            else None
        ),

        "genres": str(row.genre_text),

        "local_score": (
            float(row.avg_rating)
            if pd.notna(row.avg_rating)
            else None
        ),

        "rating": None,
        "poster": None,
        "plot": "",
    }


# ==========================================
# MATCH SEARCH RESULTS
# ==========================================

def best_search_match(
    results,
    title,
    year,
):

    target = normalize_title(title)

    exact_matches = [
        movie
        for movie in results
        if normalize_title(
            movie.get("title", "")
        ) == target
    ]

    if not exact_matches:
        return None

    for movie in exact_matches:

        if (
            year
            and str(movie.get("year"))
            == str(year)
        ):
            return movie

    if not year:
        return exact_matches[0]

    return None


# ==========================================
# IMDb ENRICHMENT
# ==========================================

def enrich(movie, key):
    """
    Fetch IMDb poster, rating and
    details for a MovieLens movie.
    """

    result = dict(movie)

    if not key:
        return result

    imdb_id = result.get("id")

    # Search by title for old MovieLens links.

    if not imdb_id:

        found = cached_search(
            key,
            original_title(
                result.get("title", "")
            ),
        )

        match = best_search_match(
            found,
            result.get("title"),
            result.get("year"),
        )

        if match:

            for field in (
                "id",
                "poster",
                "rating",
                "genres",
                "plot",
            ):

                if meaningful(
                    match.get(field)
                ):
                    result[field] = match[field]

            imdb_id = match.get("id")

    # Request full details if IMDb ID exists.

    if imdb_id:

        details = cached_details(
            key,
            imdb_id,
        )

        for field in (
            "title",
            "poster",
            "rating",
            "genres",
            "plot",
            "year",
        ):

            value = details.get(field)

            if meaningful(value):
                result[field] = value

        result["id"] = imdb_id

    return result


# ==========================================
# MOVIE CARD
# ==========================================

def show_card(movie, unique_key):

    title = escape(
        str(
            movie.get("title")
            or "بدون عنوان"
        )
    )

    poster = movie.get("poster")

    if (
        isinstance(poster, str)
        and poster.startswith("https://")
    ):

        artwork = (
            '<img loading="lazy" '
            'alt="Movie poster" src="'
            + escape(
                poster,
                quote=True,
            )
            + '">'
        )

    else:
        artwork = "🎞️"

    rating = movie.get("rating")
    local_score = movie.get("local_score")

    if meaningful(rating):

        rating_text = (
            "IMDb "
            + escape(str(rating))
            + "/10"
        )

    elif meaningful(local_score):

        rating_text = (
            f"MovieLens "
            f"{float(local_score):.1f}/5"
        )

    else:
        rating_text = "بدون امتیاز"

    year = escape(
        str(
            movie.get("year")
            or ""
        )
    )

    # Single-line HTML prevents raw
    # Markdown code block rendering.

    html = (
        '<div class="film-card">'
        '<div class="poster">'
        + artwork
        + '</div>'
        '<div class="film-name">'
        + title
        + '</div>'
        '<div class="film-meta">'
        '★ '
        + rating_text
        + ' · '
        + year
        + '</div>'
        '</div>'
    )

    st.markdown(
        html,
        unsafe_allow_html=True,
    )

    if st.button(
        "🎬 جزئیات و داستان",
        key=unique_key,
        use_container_width=True,
    ):

        st.session_state[
            "selected_movie"
        ] = dict(movie)

        st.session_state.pop(
            "summary",
            None,
        )

        st.session_state.pop(
            "summary_id",
            None,
        )

        st.rerun()


# ==========================================
# MOVIE GRID
# ==========================================

def grid(
    items,
    prefix,
    key,
    lookup=False,
):

    items = list(items)

    if not items:
        st.info(
            "فیلمی برای نمایش وجود ندارد."
        )
        return

    for start in range(
        0,
        len(items),
        4,
    ):

        columns = st.columns(
            4,
            gap="medium",
        )

        batch = items[
            start:start + 4
        ]

        for index, movie in enumerate(batch):

            with columns[index]:

                view = dict(movie)

                if lookup and key:

                    try:
                        view = enrich(
                            view,
                            key,
                        )

                    except ServiceError as exc:
                        st.caption(
                            "IMDb: " + str(exc)
                        )

                identity = (
                    view.get("movie_id")
                    or view.get("id")
                    or f"{start + index}"
                )

                card_key = (
                    f"{prefix}_"
                    f"{start + index}_"
                    f"{identity}"
                )

                show_card(
                    view,
                    card_key,
                )


# ==========================================
# SIDEBAR
# ==========================================

with st.sidebar:

    st.title(
        "FRAME | قاب سینما"
    )

    st.caption(
        "راهنمای شخصی دنیای فیلم"
    )

    with st.expander(
        "وضعیت اتصال سرویس‌ها",
        expanded=False,
    ):

        endpnt_key = config_value("ENDPNT_API_KEY")
        ai_key = config_value("IRANROUTER_API_KEY")
        ai_base = config_value("IRANROUTER_BASE_URL", default="https://iranrouter.com/v1")
        ai_model = config_value("IRANROUTER_MODEL")
        st.caption("کلیدها فقط از فایل .env یا متغیرهای محیطی خوانده می‌شوند.")
        st.write("سرویس تصاویر: " + ("آماده تنظیم" if endpnt_key else "کلید وارد نشده"))
        st.write("دستیار هوشمند: " + ("آماده تنظیم" if ai_key and ai_model else "تنظیم نشده"))

        if st.button(
            "بررسی اتصال تصاویر",
            use_container_width=True,
        ):

            try:

                result = cached_details(
                    endpnt_key,
                    "tt0133093",
                )

                st.success(
                    "Endpnt: "
                    + str(result["title"])
                    + " · IMDb "
                    + str(result["rating"])
                )

            except ServiceError as exc:

                st.error(
                    "Endpnt: "
                    + str(exc)
                )

        if st.button(
            "بررسی اتصال هوش مصنوعی",
            use_container_width=True,
        ):

            try:

                answer = ai_chat(
                    ai_key,
                    ai_base,
                    ai_model,
                    [
                        {
                            "role": "user",
                            "content": (
                                "فقط بنویس: "
                                "اتصال برقرار است"
                            ),
                        }
                    ],
                )

                st.success(
                    "AI: " + answer
                )

            except ServiceError as exc:

                st.error(
                    "IranRouter: "
                    + str(exc)
                )

        st.caption(
            "اگر AI خطای 401 بدهد، "
            "کلید یا دسترسی حساب را بررسی کن."
        )

    st.divider()

    query = st.text_input(
        "جست‌وجو در گنجینه",
        placeholder="Toy Story",
    )

    genres = st.multiselect(
        "ژانر",
        list(GENRES),
    )

    sort = st.selectbox(
        "مرتب‌سازی",
        [
            "popular",
            "top",
            "new",
            "az",
        ],
        format_func=lambda x: {
            "popular": "محبوب‌ترین",
            "top": "برترین",
            "new": "جدیدترین",
            "az": "الفبایی",
        }[x],
    )

    show_posters = st.checkbox(
        "نمایش تصاویر و امتیاز فیلم‌ها",
        value=True,
        help=(
            "فقط فیلم‌های صفحه فعلی بررسی می‌شوند. "
            "درخواست‌ها سهمیه API مصرف می‌کنند."
        ),
    )


ai_ready = bool(
    ai_key
    and ai_model
    and "نام واقعی مدل" not in ai_model
)


# ==========================================
# HERO
# ==========================================

# Local fallback remains available even without an API key or internet.
hero_file = APP_DIR / "assets" / "hero.svg"
hero_image = "data:image/svg+xml;base64," + base64.b64encode(hero_file.read_bytes()).decode("ascii")
hero_credit = "تصویرسازی سینمایی الهام‌گرفته از فضای فیلم Interstellar"
if endpnt_key:
    try:
        featured = cached_details(endpnt_key, "tt0816692")
        if featured.get("poster"):
            hero_image = featured["poster"]
            hero_credit = "فیلم منتخب: Interstellar (2014) · تصویر از سرویس فیلم"
    except ServiceError:
        pass
hero_html = (
    '<div class="hero">'
    f'<div class="hero-art" style="background-image:url(\'{escape(hero_image, quote=True)}\')"></div>'
    '<div class="kicker">FRAME / DISCOVER CINEMA</div>'
    '<h1>داستان بعدی تو، اینجاست.</h1>'
    '<p>از میان هزاران داستان، فیلمی را پیدا کن که با حال‌وهوای امروزت هماهنگ باشد. جست‌وجو کن، کشف کن و از دستیار سینمایی کمک بگیر.</p>'
    f'<div class="hero-note">{escape(hero_credit)}</div></div>'
)

st.markdown(
    hero_html,
    unsafe_allow_html=True,
)


# ==========================================
# MAIN TABS
# ==========================================

(
    archive_tab,
    online_tab,
    rec_tab,
    chat_tab,
) = st.tabs(
    [
        "کشف فیلم‌ها",
        "جست‌وجوی جهانی",
        "برای سلیقه تو",
        "گفت‌وگو با قاب",
    ]
)


# ==========================================
# TAB 1 - MOVIELENS ARCHIVE
# ==========================================

with archive_tab:

    st.subheader(
        "گنجینه فیلم‌های کلاسیک"
    )

    filtered = filter_movies(
        movies,
        query,
        genres,
        sort=sort,
    )

    st.caption(
        f"{len(filtered):,} فیلم در آرشیو"
    )

    if query.strip() and filtered.empty:

        st.info(
            "این فیلم در دیتاست قدیمی "
            "MovieLens نیست. برای فیلم‌های جدیدتر "
            "از جست‌وجوی آنلاین IMDb استفاده کن."
        )

        if st.button(
            "🔎 جست‌وجوی همین نام در IMDb"
        ):

            st.session_state[
                "online_query"
            ] = query.strip()

            st.session_state[
                "do_online_search"
            ] = True

            st.rerun()

    # CSV EXPORT
    csv_columns = [
        "title",
        "year",
        "genre_text",
        "avg_rating",
        "rating_count",
        "imdb_url",
    ]

    csv_data = (
        filtered[csv_columns]
        .to_csv(index=False)
        .encode("utf-8-sig")
    )

    st.download_button(
        "⬇️ دانلود آرشیو CSV",
        data=csv_data,
        file_name="cinemascope_archive.csv",
        mime="text/csv",
    )

    # PAGINATION
    page_size = 4

    max_page = max(
        1,
        math.ceil(
            len(filtered) / page_size
        ),
    )

    current_page = (
        st.session_state.get(
            "archive_page",
            1,
        )
    )

    if current_page > max_page:
        st.session_state[
            "archive_page"
        ] = 1

    page = st.number_input(
        "صفحه",
        min_value=1,
        max_value=max_page,
        key="archive_page",
    )

    portion = filtered.iloc[
        (page - 1) * page_size:
        page * page_size
    ]

    movie_items = [
        local_movie(row)
        for row in portion.itertuples()
    ]

    grid(
        movie_items,
        "archive",
        endpnt_key,
        lookup=show_posters,
    )


# ==========================================
# TAB 2 - ONLINE IMDb SEARCH
# ==========================================

with online_tab:

    st.subheader(
        "جست‌وجوی جهانی"
    )

    st.caption(
        "این قسمت مستقل از دیتاست MovieLens است. "
        "فیلم The Matrix را اینجا جست‌وجو کن."
    )

    if "online_query" not in st.session_state:
        st.session_state[
            "online_query"
        ] = ""

    online_query = st.text_input(
        "نام فیلم به انگلیسی",
        key="online_query",
        placeholder="The Matrix",
    )

    trigger = st.button(
        "جست‌وجوی فیلم در Endpnt",
        type="primary",
        disabled=not bool(endpnt_key),
    )

    do_search = st.session_state.pop(
        "do_online_search",
        False,
    )

    if trigger or do_search:

        if not online_query.strip():

            st.warning(
                "نام فیلم را وارد کن."
            )

        else:

            try:

                with st.spinner(
                    "در حال جست‌وجو..."
                ):

                    results = cached_search(
                        endpnt_key,
                        online_query.strip(),
                    )

                st.session_state[
                    "online_results"
                ] = results

                st.session_state[
                    "online_term"
                ] = online_query.strip()

            except ServiceError as exc:

                st.error(
                    "Endpnt: "
                    + str(exc)
                )

    online_results = (
        st.session_state.get(
            "online_results",
            [],
        )
    )

    if online_results:

        st.caption(
            "نتایج جست‌وجو: "
            + st.session_state.get(
                "online_term",
                "",
            )
        )

        grid(
            online_results[:8],
            "online",
            endpnt_key,
            lookup=show_posters,
        )

        st.download_button(
            "⬇️ دانلود نتایج JSON",
            data=json.dumps(
                online_results,
                ensure_ascii=False,
                indent=2,
                default=str,
            ),
            file_name="imdb_search.json",
            mime="application/json",
        )

    elif st.session_state.get(
        "online_term"
    ):

        st.info(
            "نتیجه‌ای پیدا نشد. "
            "نام انگلیسی دیگری امتحان کن."
        )


# ==========================================
# TAB 3 - RECOMMENDATIONS
# ==========================================

with rec_tab:

    st.subheader(
        "برای سلیقه تو MovieLens"
    )

    user_id = st.selectbox(
        "کاربر نمونه",
        sorted(
            ratings.user_id.unique().tolist()
        ),
    )

    count = st.slider(
        "تعداد پیشنهاد",
        min_value=4,
        max_value=16,
        value=8,
        step=4,
    )

    if st.button(
        "فیلم مناسب من را پیدا کن",
        type="primary",
    ):

        matrix, sims = rec_model()

        recommended = (
            collaborative_recommendations(
                int(user_id),
                movies,
                matrix,
                sims,
                limit=count,
            )
        )

        st.session_state[
            "recs"
        ] = recommended

        st.session_state[
            "rec_user"
        ] = int(user_id)

    if (
        "recs" in st.session_state
        and st.session_state.get(
            "rec_user"
        ) == int(user_id)
    ):

        recs = (
            st.session_state["recs"]
            .head(count)
        )

        rec_items = [
            local_movie(row)
            for row in recs.itertuples()
        ]

        grid(
            rec_items,
            "rec",
            endpnt_key,
            lookup=show_posters,
        )


# ==========================================
# TAB 4 - AI CHAT
# ==========================================

with chat_tab:

    st.subheader(
        "هم‌صحبت سینمایی تو"
    )

    if not ai_ready:

        st.warning(
            "برای فعال‌سازی AI، "
            "کلید معتبر و شناسه واقعی مدل "
            "را وارد کن."
        )

    history = (
        st.session_state.setdefault(
            "chat_history",
            [],
        )
    )

    for message in history:

        with st.chat_message(
            message["role"]
        ):
            st.write(
                message["content"]
            )

    prompt = st.chat_input(
        "مثلاً یک فیلم معمایی بدون اسپویل پیشنهاد بده...",
        disabled=not ai_ready,
    )

    if prompt:

        history.append({
            "role": "user",
            "content": prompt,
        })

        with st.chat_message("user"):
            st.write(prompt)

        sample_movies = ", ".join(
            movies.nlargest(
                15,
                "weighted_rating",
            )["clean_title"].tolist()
        )

        messages = [
            {
                "role": "system",
                "content": (
                    "به فارسی درباره فیلم‌ها پاسخ بده. "
                    "اسپویل نکن و اطلاعات نامطمئن "
                    "را جعل نکن. "
                    "نمونه فیلم‌های آرشیو: "
                    + sample_movies
                ),
            }
        ] + history[-10:]

        try:

            with st.spinner(
                "در حال دریافت پاسخ..."
            ):

                answer = ai_chat(
                    ai_key,
                    ai_base,
                    ai_model,
                    messages,
                )

            history.append({
                "role": "assistant",
                "content": answer,
            })

            with st.chat_message(
                "assistant"
            ):
                st.write(answer)

        except ServiceError as exc:

            st.error(
                "IranRouter: "
                + str(exc)
            )

    if st.button(
        "پاک کردن گفتگو"
    ):

        st.session_state[
            "chat_history"
        ] = []

        st.rerun()


# ==========================================
# MOVIE DETAILS
# ==========================================

selected = st.session_state.get(
    "selected_movie"
)

if selected:

    st.divider()

    heading_col, close_col = st.columns(
        [5, 1]
    )

    with heading_col:

        st.subheader(
            "🎬 اطلاعات کامل فیلم"
        )

    with close_col:

        if st.button(
            "بستن ✖"
        ):

            st.session_state.pop(
                "selected_movie",
                None,
            )

            st.rerun()

    record = dict(selected)

    if endpnt_key:

        try:
            record = enrich(
                record,
                endpnt_key,
            )

        except ServiceError as exc:

            st.warning(
                "Endpnt: " + str(exc)
            )

    poster_col, info_col = st.columns(
        [1, 2.3],
        gap="large",
    )

    with poster_col:

        if record.get("poster"):

            st.image(
                record["poster"],
                use_container_width=True,
            )

        else:

            st.info(
                "پوستر این فیلم در دسترس نیست."
            )

    with info_col:

        movie_title = str(
            record.get("title")
            or "فیلم"
        )

        st.markdown(
            "### " + escape(movie_title)
        )

        plot = record.get("plot")

        if meaningful(plot):

            plot_html = (
                '<div class="story">'
                + escape(str(plot))
                + '</div>'
            )

            st.markdown(
                plot_html,
                unsafe_allow_html=True,
            )

        else:

            st.info(
                "Endpnt برای این فیلم "
                "خلاصه داستان نفرستاده است."
            )

        st.write(
            "📅 سال:",
            record.get("year")
            or "نامشخص",
        )

        st.write(
            "🎭 ژانر:",
            record.get("genres")
            or "نامشخص",
        )

        if meaningful(
            record.get("rating")
        ):

            st.write(
                "⭐ IMDb:",
                str(
                    record["rating"]
                ) + "/10",
            )

        else:

            st.write(
                "⭐ IMDb: نامشخص"
            )

        if meaningful(
            record.get("local_score")
        ):

            st.write(
                "⭐ MovieLens:",
                f'{float(record["local_score"]):.1f}/5',
            )

        # IMDb LINK
        if record.get("id"):

            imdb_url = (
                "https://www.imdb.com/title/"
                + record["id"]
                + "/"
            )

            st.link_button(
                "مشاهده در IMDb",
                imdb_url,
            )

        # LEGAL WATCH SEARCH
        watch_url = (
            "https://www.justwatch.com/us/search?q="
            + quote_plus(movie_title)
        )

        st.link_button(
            "🎬 پیدا کردن پخش قانونی",
            watch_url,
        )

        # JSON EXPORT
        export = json.dumps(
            record,
            ensure_ascii=False,
            indent=2,
            default=str,
        )

        st.download_button(
            "⬇️ دانلود اطلاعات JSON",
            data=export,
            file_name="movie_details.json",
            mime="application/json",
        )

        st.caption(
            "این برنامه اطلاعات فیلم را دانلود می‌کند. "
            "دانلود ویدئوی کامل نیازمند منبع "
            "و مجوز قانونی است."
        )

        # ==================================
        # AI GENERATED MOVIE SUMMARY
        # ==================================

        if not meaningful(plot):

            if st.button(
                "✨ ساخت خلاصه فارسی با AI",
                disabled=not ai_ready,
            ):

                messages = [
                    {
                        "role": "system",
                        "content": (
                            "خلاصه‌ای کوتاه، واقعی و "
                            "بدون اسپویل به فارسی بنویس. "
                            "اگر از اطلاعات مطمئن نیستی، "
                            "صریحاً اعلام کن."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"فیلم {movie_title} "
                            f"محصول {record.get('year')}. "
                            f"ژانر: {record.get('genres')}. "
                            "خلاصه داستان چیست؟"
                        ),
                    },
                ]

                try:

                    with st.spinner(
                        "در حال ساخت خلاصه..."
                    ):

                        answer = ai_chat(
                            ai_key,
                            ai_base,
                            ai_model,
                            messages,
                        )

                    identity = (
                        record.get("id")
                        or record.get("movie_id")
                        or movie_title
                    )

                    st.session_state[
                        "summary"
                    ] = answer

                    st.session_state[
                        "summary_id"
                    ] = identity

                except ServiceError as exc:

                    st.error(
                        "IranRouter: "
                        + str(exc)
                    )

            current_id = (
                record.get("id")
                or record.get("movie_id")
                or movie_title
            )

            if (
                st.session_state.get(
                    "summary_id"
                ) == current_id
                and st.session_state.get(
                    "summary"
                )
            ):

                st.caption(
                    "این خلاصه توسط هوش مصنوعی "
                    "تولید شده و متن رسمی IMDb نیست."
                )

                st.write(
                    st.session_state[
                        "summary"
                    ]
                )


# ==========================================
# FOOTER
# ==========================================

st.divider()

st.caption(
    "FRAME · MovieLens 100K · "
    "IMDb via Endpnt · AI via IranRouter"
)
