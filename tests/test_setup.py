"""Setup steps 3 to 5: find or unzip the CSV, load it, count the rows."""

import gzip
import shutil

import pytest
from tiny_csv import tiny_rows, write_csv

from mco1 import setup

TINY_ROWS = 20


def zip_file(source):
    target = source.with_name(source.name + ".gz")
    with source.open("rb") as raw, gzip.open(target, "wb") as packed:
        shutil.copyfileobj(raw, packed)
    source.unlink()
    return target


def test_given_csv_when_setting_up_then_it_loads_and_a_repeat_adds_nothing(
    etl_database, tmp_path
):
    folder = tmp_path / "clean"
    folder.mkdir()
    write_csv(folder / "green_taxi.csv", tiny_rows())

    first = setup.prepare_and_load(folder, etl_database)
    second = setup.prepare_and_load(folder, etl_database)

    assert first == second == TINY_ROWS


def test_given_only_gz_when_setting_up_then_it_unzips_and_loads(etl_database, tmp_path):
    folder = tmp_path / "clean"
    folder.mkdir()
    zip_file(write_csv(folder / "green_taxi.csv", tiny_rows()))

    rows = setup.prepare_and_load(folder, etl_database)

    assert rows == TINY_ROWS
    assert (folder / "green_taxi.csv").exists()


def test_given_no_data_when_setting_up_then_it_builds_the_csvs_first(
    tmp_path, monkeypatch
):
    calls = []
    monkeypatch.setattr(setup, "build_csvs", lambda full: calls.append(full))

    setup.find_data(tmp_path / "clean", full=False)

    assert calls == [False]


def test_given_csv_already_there_when_setting_up_then_nothing_is_built(
    tmp_path, monkeypatch
):
    write_csv(tmp_path / "green_taxi.csv", tiny_rows())
    monkeypatch.setattr(setup, "build_csvs", lambda full: pytest.fail("built"))

    assert setup.find_data(tmp_path) == tmp_path


def test_given_quick_setup_when_two_files_exist_then_only_green_is_loaded(tmp_path):
    (tmp_path / "green_taxi.csv").write_text("x")
    (tmp_path / "yellow_taxi.csv").write_text("x")

    assert setup.csv_to_load(tmp_path, full=False) == tmp_path / "green_taxi.csv"
    assert setup.csv_to_load(tmp_path, full=True) == tmp_path


def test_given_no_env_file_when_setting_up_then_it_is_made_from_the_example(
    tmp_path, monkeypatch
):
    example = tmp_path / ".env.example"
    example.write_text(
        "POSTGRES_USER=your_database_user\nPOSTGRES_DB=your_database_name\n"
    )
    monkeypatch.setattr(setup, "ENV_EXAMPLE", example)
    monkeypatch.setattr(setup, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(setup, "load_dotenv", lambda path: None)

    setup.ensure_env_file()

    assert (tmp_path / ".env").read_text() == "POSTGRES_USER=mco1\nPOSTGRES_DB=mco1\n"


def test_given_an_env_file_when_setting_up_then_it_is_left_alone(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("MINE=1")
    monkeypatch.setattr(setup, "ENV_FILE", tmp_path / ".env")

    setup.ensure_env_file()

    assert (tmp_path / ".env").read_text() == "MINE=1"
