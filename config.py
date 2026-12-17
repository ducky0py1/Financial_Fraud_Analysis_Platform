"""Application configuration loaded from environment variables.

Values are read from the process environment, optionally populated from a
local ``.env`` file (never committed). See ``.env.example`` for the list of
variables.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent

REQUIRED_VARIABLES = ("MONGO_URI", "NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD")

DEFAULTS = {
    "MONGO_DB_NAME": "fraud_platform",
    "NEO4J_DATABASE": "neo4j",
}


class ConfigError(RuntimeError):
    """Raised when the configuration is incomplete."""


@dataclass(frozen=True)
class Settings:
    mongo_uri: str
    mongo_db_name: str
    neo4j_uri: str
    neo4j_user: str
    neo4j_password: str
    neo4j_database: str

    def __repr__(self) -> str:  # never print the password
        return (
            f"Settings(mongo_uri={self.mongo_uri!r}, mongo_db_name={self.mongo_db_name!r}, "
            f"neo4j_uri={self.neo4j_uri!r}, neo4j_user={self.neo4j_user!r}, "
            f"neo4j_password='***', neo4j_database={self.neo4j_database!r})"
        )


def load_settings(env_file: str | os.PathLike | None = None, environ=None) -> Settings:
    """Build the settings, raising ConfigError with a clear message if a variable is missing.

    ``environ`` can be passed explicitly (used by the tests); by default the
    ``.env`` file at the project root is loaded into ``os.environ`` first.
    """
    if environ is None:
        load_dotenv(env_file or PROJECT_ROOT / ".env", override=False)
        environ = os.environ

    missing = [name for name in REQUIRED_VARIABLES if not str(environ.get(name, "")).strip()]
    if missing:
        raise ConfigError(
            "Missing configuration variable(s): "
            + ", ".join(missing)
            + ". Copy .env.example to .env and fill in the values."
        )

    def get(name: str) -> str:
        value = str(environ.get(name, "")).strip()
        return value or DEFAULTS[name]

    return Settings(
        mongo_uri=environ["MONGO_URI"].strip(),
        mongo_db_name=get("MONGO_DB_NAME"),
        neo4j_uri=environ["NEO4J_URI"].strip(),
        neo4j_user=environ["NEO4J_USER"].strip(),
        neo4j_password=environ["NEO4J_PASSWORD"],
        neo4j_database=get("NEO4J_DATABASE"),
    )
