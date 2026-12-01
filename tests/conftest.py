import pytest

from analytics import normalize

PLAYER_COLUMNS = ("player_id", "player", "country", "rank", "surface", "wins", "losses")
COUNTRY_COLUMNS = ("country", "surface", "wins", "losses")


@pytest.fixture
def player_rows():
    return [
        (1, "Fixture Player A", "AAA", 4, "Clay", 8, 2),
        (1, "Fixture Player A", "AAA", 4, "Grass", 0, 0),
        (2, "Fixture Player B", "AAA", 31, "Clay", 0, 1),
        (3, "Fixture Player C", "BBB", 52, "Faster Hard", 2, 2),
    ]


@pytest.fixture
def view_data(player_rows):
    countries = [("AAA", "Clay", 8, 3), ("BBB", "Faster Hard", 2, 2)]
    return normalize(player_rows, PLAYER_COLUMNS, player=True), normalize(countries, COUNTRY_COLUMNS)
