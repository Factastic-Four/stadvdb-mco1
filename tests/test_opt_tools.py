import json
import sys

import psycopg
import pytest
from tiny_csv import tiny_rows, write_csv

from mco1 import setup

sys.path.insert(0, str(setup.ROOT / "scripts" / "opt"))
import tools  # noqa: E402


def setting(conn: psycopg.Connection, name: str) -> str:
    row = conn.execute("SELECT current_setting(%s)", (name,)).fetchone()
    assert row is not None
    return row[0]


@pytest.fixture
def tiny_database(etl_database, tmp_path, monkeypatch):
    folder = tmp_path / "clean"
    folder.mkdir()
    write_csv(folder / "green_taxi.csv", tiny_rows())
    setup.prepare_and_load(folder, etl_database)
    monkeypatch.setattr(
        tools, "connect", lambda: psycopg.connect(etl_database, autocommit=True)
    )
    monkeypatch.setattr(tools, "BENCH", tmp_path)
    return etl_database


def existing_views(url: str) -> set[str]:
    with psycopg.connect(url) as conn:
        rows = conn.execute(
            "SELECT matviewname FROM pg_matviews WHERE schemaname = 'warehouse'"
        ).fetchall()
    return {row[0] for row in rows}


def test_given_small_b_when_building_views_then_all_five_exist(tiny_database, capsys):
    code = tools.build_views()

    assert code == 0
    assert existing_views(tiny_database) == {
        "mv_trip_a",
        "mv_trip_b",
        "mv_trip_c",
        "mv_trip_d",
        "mv_trip_e",
    }
    assert "mv_trip_a:" in capsys.readouterr().out


def test_given_b_over_the_limit_when_building_views_then_it_stops_before_c(
    tiny_database, monkeypatch, capsys
):
    monkeypatch.setattr(tools, "MAX_B_ROWS", 1)

    code = tools.build_views()

    output = capsys.readouterr().out
    assert code == 2
    assert existing_views(tiny_database) == {"mv_trip_a", "mv_trip_b"}
    assert "STOP: mv_trip_b has" in output
    assert "drop vendor_key from B first" in output
    assert "mv_trip_c, mv_trip_d and mv_trip_e were not built" in output


FAKE_HOST = {
    "os": {"name": "Test OS", "kernel": "1.0"},
    "cpu": {"model": "Test CPU", "logical_cores": 2},
    "ram_gib": 1.0,
    "disk": "ssd",
    "python": "3.11",
    "docker": {
        "server_version": "1.0",
        "docker_desktop": False,
        "memory_total_gib": 1.0,
        "memory_total_meaning": "the host RAM (Docker Engine has no VM cap)",
        "cpus": 2,
        "container_memory_limit": "none",
        "container_cpu_limit": "none",
        "running_containers": ["mco1-db (postgres:16)"],
    },
}


@pytest.fixture
def env_check(sample_database_url, tmp_path, monkeypatch):
    monkeypatch.setattr(
        tools, "connect", lambda: psycopg.connect(sample_database_url, autocommit=True)
    )
    monkeypatch.setattr(tools.hostinfo, "host_info", lambda: FAKE_HOST)
    monkeypatch.setattr(tools, "ENV_CHECK", tmp_path / "env.json")
    monkeypatch.setattr(tools, "listening_ports", lambda: [])
    with psycopg.connect(sample_database_url) as conn:
        current = {name: setting(conn, name) for name in tools.BASELINE_SETTINGS}
    monkeypatch.setattr(tools, "BASELINE_SETTINGS", current)
    return current


@pytest.mark.parametrize(
    ("current", "expected", "same"),
    [
        ("256MB", "256MB", True),
        ("262144kB", "256MB", True),
        ("4GB", "4096MB", True),
        ("on", "ON", True),
        ("4MB", "8MB", False),
        ("off", "on", False),
    ],
)
def test_given_two_setting_texts_when_comparing_then_units_are_normalized(
    current, expected, same
):
    assert tools.same_setting(current, expected) is same


def test_given_matching_settings_when_checking_env_then_it_passes_and_records_the_host(
    env_check, capsys
):
    code = tools.check_env(allow_settings=False)

    output = capsys.readouterr().out
    recorded = json.loads(tools.ENV_CHECK.read_text())
    assert code == 0
    assert "OS: Test OS" in output
    assert "Container memory limit: none" in output
    assert recorded["settings_differ_from_baseline"] == []
    assert recorded["postgres"]["version"].startswith("PostgreSQL")
    assert recorded["cpu"]["model"] == "Test CPU"


def test_given_different_settings_when_checking_env_then_it_refuses_unless_allowed(
    env_check, monkeypatch, capsys
):
    monkeypatch.setattr(tools, "BASELINE_SETTINGS", {**env_check, "work_mem": "999MB"})

    refused = tools.check_env(allow_settings=False)
    refused_output = capsys.readouterr().out
    allowed = tools.check_env(allow_settings=True)

    assert refused == 1
    assert "work_mem: baseline 999MB" in refused_output
    assert "--allow-settings" in refused_output
    assert allowed == 0
    assert json.loads(tools.ENV_CHECK.read_text())["settings_override_used"] is True


def test_given_another_container_when_checking_env_then_it_aborts(
    env_check, monkeypatch, capsys
):
    other = {**FAKE_HOST, "docker": {**FAKE_HOST["docker"]}}
    other["docker"]["running_containers"] = ["mco1-db (postgres:16)", "x (redis)"]
    monkeypatch.setattr(tools.hostinfo, "host_info", lambda: other)

    assert tools.check_env(allow_settings=False) == 1
    assert "stop these first: x" in capsys.readouterr().out
