import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.sqlite3"))
    with TestClient(app) as test_client:
        yield test_client


def add_team(client, name):
    response = client.post("/api/teams", json={"name": name})
    assert response.status_code == 201
    return response.json()


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_and_list_teams(client):
    team = add_team(client, "ФК Молния")
    response = client.get("/api/teams")
    assert response.status_code == 200
    assert response.json() == [{"id": team["id"], "name": "ФК Молния"}]


def test_duplicate_team_name_is_rejected_case_insensitively(client):
    add_team(client, "Сокол")
    response = client.post("/api/teams", json={"name": "сокол"})
    assert response.status_code == 409


def test_duplicate_cyrillic_team_name_with_whitespace_is_rejected(client):
    add_team(client, "  СОВА  ")
    response = client.post("/api/teams", json={"name": "сова"})
    assert response.status_code == 409


def test_empty_team_name_is_rejected(client):
    response = client.post("/api/teams", json={"name": "   "})
    assert response.status_code == 422


def test_match_is_saved_and_returned_with_team_names(client):
    home = add_team(client, "Альфа")
    away = add_team(client, "Бета")
    response = client.post("/api/matches", json={
        "home_team_id": home["id"], "away_team_id": away["id"],
        "home_score": 2, "away_score": 1,
    })
    assert response.status_code == 201
    assert response.json()["home_team"] == "Альфа"
    assert response.json()["away_team"] == "Бета"
    assert client.get("/api/matches").json()[0]["home_score"] == 2


def test_team_cannot_play_against_itself(client):
    team = add_team(client, "Один клуб")
    response = client.post("/api/matches", json={
        "home_team_id": team["id"], "away_team_id": team["id"],
        "home_score": 1, "away_score": 0,
    })
    assert response.status_code == 422


def test_match_requires_existing_teams(client):
    response = client.post("/api/matches", json={
        "home_team_id": 100, "away_team_id": 101,
        "home_score": 0, "away_score": 0,
    })
    assert response.status_code == 404


def test_negative_score_is_rejected(client):
    first = add_team(client, "Красные")
    second = add_team(client, "Синие")
    response = client.post("/api/matches", json={
        "home_team_id": first["id"], "away_team_id": second["id"],
        "home_score": -1, "away_score": 0,
    })
    assert response.status_code == 422


def test_standings_calculation_and_sorting(client):
    alpha = add_team(client, "Альфа")
    beta = add_team(client, "Бета")
    gamma = add_team(client, "Гамма")

    fixtures = [
        (alpha, beta, 3, 1),
        (beta, gamma, 2, 2),
        (alpha, gamma, 0, 0),
    ]
    for home, away, hs, aw in fixtures:
        result = client.post("/api/matches", json={
            "home_team_id": home["id"], "away_team_id": away["id"],
            "home_score": hs, "away_score": aw,
        })
        assert result.status_code == 201

    table = client.get("/api/standings").json()
    assert [row["team"] for row in table] == ["Альфа", "Гамма", "Бета"]
    assert table[0]["points"] == 4
    assert table[0]["wins"] == 1 and table[0]["draws"] == 1
    assert table[0]["goal_difference"] == 2
    assert table[1]["points"] == 2
    assert table[2]["points"] == 1
    assert table[1]["goal_difference"] == 0
    assert table[2]["goal_difference"] == -2


def test_delete_match_updates_standings(client):
    first = add_team(client, "Восток")
    second = add_team(client, "Запад")
    match = client.post("/api/matches", json={
        "home_team_id": first["id"], "away_team_id": second["id"],
        "home_score": 1, "away_score": 0,
    }).json()
    response = client.delete(f"/api/matches/{match['id']}")
    assert response.status_code == 204
    assert client.get("/api/standings").json()[0]["points"] == 0
    assert client.get("/api/matches").json() == []


def test_standings_tie_break_by_goal_difference(client):
    first = add_team(client, "Альфа")
    second = add_team(client, "Бета")
    third = add_team(client, "Гамма")
    games = [
        (first, second, 1, 0),
        (second, third, 4, 0),
        (third, first, 1, 0),
    ]
    for home, away, hs, aw in games:
        response = client.post("/api/matches", json={
            "home_team_id": home["id"], "away_team_id": away["id"],
            "home_score": hs, "away_score": aw,
        })
        assert response.status_code == 201

    table = client.get("/api/standings").json()
    assert [row["team"] for row in table] == ["Бета", "Альфа", "Гамма"]
    assert [row["points"] for row in table] == [3, 3, 3]
    assert [row["goal_difference"] for row in table] == [3, 0, -3]


def test_delete_unknown_match_returns_404(client):
    response = client.delete("/api/matches/999")
    assert response.status_code == 404


def test_home_page_is_available(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Турнирная таблица любительской лиги" in response.text
