import pytest

from config import ConfigError, load_settings

FULL_ENV = {
    "MONGO_URI": "mongodb://localhost:27017",
    "NEO4J_URI": "bolt://localhost:7687",
    "NEO4J_USER": "neo4j",
    "NEO4J_PASSWORD": "secret",
}


def test_loads_complete_configuration_with_defaults():
    settings = load_settings(environ=FULL_ENV)
    assert settings.mongo_db_name == "fraud_platform"
    assert settings.neo4j_database == "neo4j"
    assert settings.neo4j_password == "secret"


def test_missing_variables_give_a_clear_message():
    env = dict(FULL_ENV, NEO4J_PASSWORD="", MONGO_URI="  ")
    with pytest.raises(ConfigError) as exc:
        load_settings(environ=env)
    assert "MONGO_URI" in str(exc.value)
    assert "NEO4J_PASSWORD" in str(exc.value)
    assert ".env.example" in str(exc.value)


def test_password_is_not_printed():
    assert "secret" not in repr(load_settings(environ=FULL_ENV))
