"""Saved transcripts must load whatever the run's directory is called.

The history reader opens ``agents.db`` through a SQLite URI. A directory name
holding ``#``, ``?`` or ``%`` is ordinary on POSIX, and interpolating it into
``file:{path}?mode=ro`` changes which path is opened: the reader returned no
history and, worse, created an empty database beside the run.
"""

from __future__ import annotations

import json
import os
import sqlite3

import pytest

from strix.core.paths import runtime_state_dir
from strix.interface.tui.history import _read_only_uri, load_session_history


# '?' cannot appear in a Windows file name, so that case is POSIX-only.
NAMES = ["plain", "project space", "project#1", "project%23", "project%25"]


def _write_history(run_dir, content: str = "Saved answer") -> None:
    state_dir = runtime_state_dir(run_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(state_dir / "agents.db")
    connection.execute(
        "CREATE TABLE agent_messages ("
        "id INTEGER PRIMARY KEY, session_id TEXT, message_data TEXT, created_at TEXT)"
    )
    connection.execute(
        "INSERT INTO agent_messages VALUES (1, ?, ?, ?)",
        (
            "root",
            json.dumps({"role": "assistant", "content": content}),
            "2026-01-01T00:00:00+00:00",
        ),
    )
    connection.commit()
    connection.close()


@pytest.mark.parametrize("name", NAMES + ([] if os.name == "nt" else ["project?1"]))
def test_a_saved_transcript_loads_from_any_directory_name(tmp_path, name: str) -> None:
    run_dir = tmp_path / name / "strix_runs" / "sample"
    _write_history(run_dir)
    before = {path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*")}

    items = load_session_history(run_dir, ["root"])

    assert [item["content"] for _agent, item, _ts in items] == ["Saved answer"]
    # Nothing was created beside the run: the reader opened the run's own file.
    assert {path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*")} == before


def test_a_missing_database_is_not_created_beside_the_run(tmp_path) -> None:
    run_dir = tmp_path / "project#1" / "strix_runs" / "sample"
    runtime_state_dir(run_dir).mkdir(parents=True)

    assert load_session_history(run_dir, ["root"]) == []
    # mode=ro survived the path, so a missing database is an error, not a file
    # to create: the stray 'project' beside the run is what this pins.
    assert not (tmp_path / "project").exists()
    assert list(tmp_path.rglob("agents.db")) == []


def test_the_read_only_uri_percent_encodes_the_path(tmp_path) -> None:
    uri = _read_only_uri(tmp_path / "project#1" / "agents.db")
    assert uri.endswith("?mode=ro")
    assert "#" not in uri.split("?mode=ro")[0]
    assert "%23" in uri
    assert " " not in uri
