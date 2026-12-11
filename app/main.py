from __future__ import annotations

import os
import sqlite3
import unicodedata
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Response, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR.parent / "data" / "league.db"


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Турнирная таблица любительской лиги",
    description=(
        "Сервис для ведения списка команд, регистрации результатов матчей "
        "и автоматического расчёта турнирной таблицы."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


def database_path() -> Path:
    """Read the database path at call time to make tests isolated."""
    return Path(os.getenv("DATABASE_PATH", str(DEFAULT_DB_PATH)))


def connect() -> sqlite3.Connection:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db() -> None:
    with closing(connect()) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS teams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                name_key TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS matches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                home_team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE RESTRICT,
                away_team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE RESTRICT,
                home_score INTEGER NOT NULL CHECK(home_score >= 0),
                away_score INTEGER NOT NULL CHECK(away_score >= 0),
                CHECK(home_team_id <> away_team_id)
            );
            """
        )
        columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(teams)").fetchall()
        }
        if "name_key" not in columns:
            connection.execute("ALTER TABLE teams ADD COLUMN name_key TEXT")
            existing = connection.execute("SELECT id, name FROM teams ORDER BY id").fetchall()
            used_keys: set[str] = set()
            for row in existing:
                key = unicodedata.normalize("NFKC", row["name"]).strip().casefold()
                if key in used_keys:
                    key = f"{key}#{row['id']}"
                used_keys.add(key)
                connection.execute(
                    "UPDATE teams SET name_key = ? WHERE id = ?", (key, row["id"])
                )
            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_teams_name_key ON teams(name_key)"
            )


def normalize_team_name(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip().casefold()


class TeamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Название команды не может быть пустым")
        return value


class Team(BaseModel):
    id: int
    name: str


class MatchCreate(BaseModel):
    home_team_id: int = Field(gt=0)
    away_team_id: int = Field(gt=0)
    home_score: int = Field(ge=0, le=999)
    away_score: int = Field(ge=0, le=999)

    @field_validator("away_team_id")
    @classmethod
    def different_teams(cls, value: int, info):
        home = info.data.get("home_team_id")
        if home is not None and home == value:
            raise ValueError("Команды матча должны отличаться")
        return value


class Match(BaseModel):
    id: int
    home_team_id: int
    away_team_id: int
    home_score: int
    away_score: int
    home_team: str
    away_team: str


def calculate_standings(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    teams = connection.execute("SELECT id, name FROM teams").fetchall()
    stats: dict[int, dict[str, Any]] = {
        team["id"]: {
            "team_id": team["id"],
            "team": team["name"],
            "played": 0,
            "wins": 0,
            "draws": 0,
            "losses": 0,
            "goals_for": 0,
            "goals_against": 0,
            "goal_difference": 0,
            "points": 0,
        }
        for team in teams
    }

    matches = connection.execute(
        "SELECT home_team_id, away_team_id, home_score, away_score FROM matches"
    ).fetchall()
    for match in matches:
        home = stats[match["home_team_id"]]
        away = stats[match["away_team_id"]]
        hs, aws = match["home_score"], match["away_score"]

        home["played"] += 1
        away["played"] += 1
        home["goals_for"] += hs
        home["goals_against"] += aws
        away["goals_for"] += aws
        away["goals_against"] += hs

        if hs > aws:
            home["wins"] += 1
            away["losses"] += 1
            home["points"] += 3
        elif hs < aws:
            away["wins"] += 1
            home["losses"] += 1
            away["points"] += 3
        else:
            home["draws"] += 1
            away["draws"] += 1
            home["points"] += 1
            away["points"] += 1

    for item in stats.values():
        item["goal_difference"] = item["goals_for"] - item["goals_against"]

    ordered = sorted(
        stats.values(),
        key=lambda item: (
            -item["points"],
            -item["goal_difference"],
            -item["goals_for"],
            item["team"].casefold(),
        ),
    )
    for position, item in enumerate(ordered, start=1):
        item["position"] = position
    return ordered


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home():
    return (BASE_DIR / "static" / "index.html").read_text(encoding="utf-8")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/teams", response_model=Team, status_code=status.HTTP_201_CREATED)
def create_team(payload: TeamCreate):
    name_key = normalize_team_name(payload.name)
    with closing(connect()) as connection:
        try:
            cursor = connection.execute(
                "INSERT INTO teams(name, name_key) VALUES (?, ?)",
                (payload.name, name_key),
            )
            connection.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="Команда с таким названием уже существует")
        row = connection.execute(
            "SELECT id, name FROM teams WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
    return dict(row)


@app.get("/api/teams", response_model=list[Team])
def list_teams():
    with closing(connect()) as connection:
        rows = connection.execute("SELECT id, name FROM teams ORDER BY name COLLATE NOCASE").fetchall()
    return [dict(row) for row in rows]


@app.post("/api/matches", response_model=Match, status_code=status.HTTP_201_CREATED)
def create_match(payload: MatchCreate):
    with closing(connect()) as connection:
        ids = {payload.home_team_id, payload.away_team_id}
        rows = connection.execute(
            f"SELECT id, name FROM teams WHERE id IN ({','.join('?' for _ in ids)})",
            tuple(ids),
        ).fetchall()
        by_id = {row["id"]: row["name"] for row in rows}
        if len(by_id) != 2:
            raise HTTPException(status_code=404, detail="Одна или обе команды не найдены")
        cursor = connection.execute(
            """INSERT INTO matches(home_team_id, away_team_id, home_score, away_score)
               VALUES (?, ?, ?, ?)""",
            (
                payload.home_team_id,
                payload.away_team_id,
                payload.home_score,
                payload.away_score,
            ),
        )
        connection.commit()
        return {
            "id": cursor.lastrowid,
            **payload.model_dump(),
            "home_team": by_id[payload.home_team_id],
            "away_team": by_id[payload.away_team_id],
        }


@app.get("/api/matches", response_model=list[Match])
def list_matches():
    with closing(connect()) as connection:
        rows = connection.execute(
            """
            SELECT m.id, m.home_team_id, m.away_team_id, m.home_score, m.away_score,
                   h.name AS home_team, a.name AS away_team
            FROM matches m
            JOIN teams h ON h.id = m.home_team_id
            JOIN teams a ON a.id = m.away_team_id
            ORDER BY m.id DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


@app.delete("/api/matches/{match_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_match(match_id: int):
    with closing(connect()) as connection:
        cursor = connection.execute("DELETE FROM matches WHERE id = ?", (match_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Матч не найден")
        connection.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/api/standings")
def standings():
    with closing(connect()) as connection:
        return calculate_standings(connection)
