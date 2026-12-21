import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from recommender import load_catalog, build_similarity, collaborative_recommendations, filter_movies


def test_all_movies_and_ratings_present():
    movies, ratings = load_catalog()
    assert len(movies) == 1682
    assert movies.movie_id.is_unique
    assert len(ratings) == 100000
    assert ratings.user_id.nunique() == 943
    assert len(movies[movies.title == "Chasing Amy (1997)"]) == 2


def test_search_and_genre_filters():
    movies, _ = load_catalog()
    result = filter_movies(movies, query="toy story")
    assert any("Toy Story" in t for t in result.title)
    result = filter_movies(movies, genres=["Comedy", "Action"], match_all=True)
    assert ((result["Comedy"] == 1) & (result["Action"] == 1)).all()
    assert len(filter_movies(movies)) == 1682
    assert len(filter_movies(movies, year_range=(1922, 1998))) == 1682


def test_recommendations_do_not_include_watched_movies():
    movies, ratings = load_catalog()
    matrix, similarity = build_similarity(ratings)
    result = collaborative_recommendations(1, movies, matrix, similarity, limit=12)
    assert 0 < len(result) <= 12
    seen = set(ratings.loc[ratings.user_id == 1, "movie_id"])
    assert not (set(result.movie_id) & seen)
    assert result.movie_id.is_unique
    assert (result.predicted_rating >= 1).all()
    assert (result.predicted_rating <= 5).all()
