from datetime import date, timedelta
import json

import pytest

from aion import project_status


@pytest.mark.parametrize("prompt", ["What's Elaria's project status?", "What is Elari's status?", "AION, how's Elari doing?", "What is the project status of Alaria?", "What is the project status of Euleria?"])
def test_elaria_alias_and_attributed_followup(prompt):
    record = project_status.lookup_project(prompt)
    assert record["project"] == "elaria"
    assert "2026-09-03" in record["reply"]
    assert "buyer-application-pack.md" in record["reply"]
    assert "stale" in record["reply"]
    assert project_status.lookup_project("What's blocking it?", record["project"]) == record
    assert project_status.lookup_project("What's blocking it?")["project"] is None


def test_existing_aion_status_question_uses_latest_record():
    result = project_status.lookup_project("Where are we in building your OS?")
    assert result["project"] == "aion"
    assert "2026-11-28" in result["reply"]
    assert "Physical microphone-to-speaker" in result["reply"]


def test_missing_and_newer_record(monkeypatch, tmp_path):
    path = tmp_path / "records.json"
    monkeypatch.setattr(project_status, "RECORDS", path)
    assert "unknown" in project_status.lookup_project("Elaria status")["reply"]
    path.write_text(json.dumps({"elaria": [
        {"date": date.today().isoformat(), "source": "new source", "complete": [], "blockers": ["A blocker."]},
        {"date": (date.today() - timedelta(days=45)).isoformat(), "source": "old source", "complete": [], "blockers": []},
    ]}))
    answer = project_status.lookup_project("Elaria status")["reply"]
    assert "new source" in answer and "old source" not in answer and "stale" not in answer


def test_unknown_named_project_does_not_fall_back_to_aion():
    assert project_status.lookup_project("What is the project status of Orion?")["project"] is None
