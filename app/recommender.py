
"""MovieLens 100K data and recommendation engine."""

from __future__ import annotations

from pathlib import Path
import re

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"

GENRES = (
    "Action", "Adventure", "Animation", "Children's",
    "Comedy", "Crime", "Documentary", "Drama", "Fantasy",
    "Film-Noir", "Horror", "Musical", "Mystery",
    "Romance", "Sci-Fi", "Thriller", "War", "Western",
)

ITEM_COLS = (
    "movie_id", "title", "release_date",
    "video_release_date", "imdb_url", "unknown",
    *GENRES,
)


def load_catalog(
    data_dir: Path = DATA_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load all movies and their ratings."""

    movies = pd.read_csv(
        data_dir / "u.item",
        sep="|",
        header=None,
        encoding="latin-1",
        names=ITEM_COLS,
        usecols=range(24),
        engine="python",
    )

    ratings = pd.read_csv(
        data_dir / "u.data",
        sep="\t",
        header=None,
        names=[
            "user_id",
            "movie_id",
            "rating",
            "timestamp",
        ],
    )

    movies["year"] = pd.to_numeric(
        movies["title"].str.extract(
            r"\((\d{4})\)\s*$"
        )[0],
        errors="coerce",
    ).astype("Int64")

    movies["clean_title"] = (
        movies["title"].str.replace(
            r"\s*\(\d{4}\)\s*$",
            "",
            regex=True,
        )
    )

    movies["genre_text"] = movies.apply(
        lambda row: ", ".join(
            genre
            for genre in GENRES
            if row[genre] == 1
        ) or "Uncategorized",
        axis=1,
    )

    movies["imdb_url"] = (
        movies["imdb_url"]
        .fillna("")
        .where(
            movies["imdb_url"]
            .fillna("")
            .str.startswith(
                ("https://", "http://")
            ),
            "",
        )
    )

    stats = (
        ratings.groupby("movie_id")["rating"]
        .agg(
            rating_count="count",
            avg_rating="mean",
        )
        .reset_index()
    )

    movies = movies.merge(
        stats,
        on="movie_id",
        how="left",
        validate="one_to_one",
    )

    movies["rating_count"] = (
        movies["rating_count"]
        .fillna(0)
        .astype(int)
    )

    movies["avg_rating"] = (
        movies["avg_rating"].astype(float)
    )

    global_mean = float(
        ratings["rating"].mean()
    )

    prior = 20.0

    movies["weighted_rating"] = (
        movies["rating_count"]
        * movies["avg_rating"].fillna(global_mean)
        + prior * global_mean
    ) / (
        movies["rating_count"] + prior
    )

    movies = movies.sort_values(
        "movie_id"
    ).reset_index(drop=True)

    return movies, ratings


def build_similarity(
    ratings: pd.DataFrame,
) -> tuple[pd.DataFrame, np.ndarray]:
    """Calculate user similarity using movie IDs."""

    matrix = ratings.pivot_table(
        index="user_id",
        columns="movie_id",
        values="rating",
    )

    dense = matrix.fillna(0).to_numpy(
        dtype=np.float32
    )

    norms = np.linalg.norm(
        dense,
        axis=1,
    )

    norms[norms == 0] = 1

    dense = dense / norms[:, None]

    similarities = dense @ dense.T

    np.fill_diagonal(
        similarities,
        0.0,
    )

    return matrix, similarities


def collaborative_recommendations(
    user_id: int,
    movies: pd.DataFrame,
    matrix: pd.DataFrame,
    similarity: np.ndarray,
    limit: int = 24,
) -> pd.DataFrame:
    """Recommend unseen movies for a MovieLens user."""

    if user_id not in matrix.index:
        return movies.head(0).copy()

    user_position = matrix.index.get_loc(
        user_id
    )

    weights = similarity[
        user_position
    ].copy()

    top_positions = np.argsort(
        weights
    )[::-1][:40]

    weights = weights[top_positions]

    valid_neighbors = weights > 0

    top_positions = top_positions[
        valid_neighbors
    ]

    weights = weights[valid_neighbors]

    if not weights.size:
        return movies.head(0).copy()

    neighbor_ratings = matrix.iloc[
        top_positions
    ].to_numpy(dtype=np.float32)

    present = ~np.isnan(
        neighbor_ratings
    )

    numerators = np.nansum(
        neighbor_ratings * weights[:, None],
        axis=0,
    )

    denominators = (
        present * weights[:, None]
    ).sum(axis=0)

    predictions = np.divide(
        numerators,
        denominators,
        out=np.full(
            len(denominators),
            np.nan,
        ),
        where=denominators > 0,
    )

    neighbor_counts = present.sum(
        axis=0
    )

    base = (
        movies.set_index("movie_id")[
            "weighted_rating"
        ]
        .reindex(matrix.columns)
    )

    confidence = neighbor_counts / (
        neighbor_counts + 3.0
    )

    scores = (
        confidence * predictions
        + (1 - confidence) * base.to_numpy()
    )

    seen = (
        matrix.loc[user_id]
        .notna()
        .to_numpy()
    )

    scores[
        seen | (neighbor_counts == 0)
    ] = np.nan

    predicted = pd.DataFrame({
        "movie_id": matrix.columns.to_numpy(),
        "predicted_rating": scores,
        "similar_raters": neighbor_counts,
    }).dropna(
        subset=["predicted_rating"]
    )

    return (
        movies.merge(
            predicted,
            on="movie_id",
            how="inner",
        )
        .sort_values(
            ["predicted_rating", "rating_count"],
            ascending=False,
        )
        .head(limit)
        .reset_index(drop=True)
    )


def filter_movies(
    movies: pd.DataFrame,
    query: str = "",
    genres: list[str] | None = None,
    year_range: tuple[int, int] | None = None,
    min_rating: float = 0.0,
    min_votes: int = 0,
    sort: str = "popular",
    match_all: bool = False,
) -> pd.DataFrame:
    """Search, filter and sort the full movie catalog."""

    filtered = movies

    if query.strip():
        filtered = filtered[
            filtered["title"].str.contains(
                re.escape(query.strip()),
                case=False,
                na=False,
            )
        ]

    if genres:
        matches = filtered[
            genres
        ].sum(axis=1)

        if match_all:
            filtered = filtered[
                matches == len(genres)
            ]
        else:
            filtered = filtered[
                matches >= 1
            ]

    if year_range is not None:
        year_match = (
            filtered["year"]
            .between(*year_range)
            .fillna(False)
        )

        known_years = movies[
            "year"
        ].dropna()

        full_range = (
            int(known_years.min()),
            int(known_years.max()),
        )

        if year_range == full_range:
            year_match = (
                year_match
                | filtered["year"].isna()
            )

        filtered = filtered[year_match]

    if min_rating > 0:
        filtered = filtered[
            filtered["avg_rating"].ge(
                min_rating
            )
        ]

    if min_votes > 0:
        filtered = filtered[
            filtered["rating_count"]
            >= min_votes
        ]

    sort_opts = {
        "popular": (
            ["rating_count", "weighted_rating"],
            [False, False],
        ),
        "top": (
            ["weighted_rating", "rating_count"],
            [False, False],
        ),
        "new": (
            ["year", "rating_count"],
            [False, False],
        ),
        "az": (
            ["clean_title", "movie_id"],
            [True, True],
        ),
    }

    by, ascending = sort_opts.get(
        sort,
        sort_opts["popular"],
    )

    return (
        filtered.sort_values(
            by,
            ascending=ascending,
            na_position="last",
        )
        .reset_index(drop=True)
    )
