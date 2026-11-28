"""Read dated, attributed project records for both conversation surfaces."""

from datetime import date
import json
from pathlib import Path
import re
from typing import Literal

Project = Literal["aion", "elaria"]
RECORDS = Path(__file__).with_name("project_records.json")
STALE_DAYS = 30
PROJECT_STATUS = re.compile(
    r"\b(status|progress|update|roadmap|block\w*|stall\w*|complete\w*|"
    r"what remains|where (?:are we|do we stand)|how(?: is| are|['’]s))\b", re.I,
)
FOLLOW_UP = re.compile(
    r"\b(?:what(?:['’]s| is) blocking|what (?:are|were) the blockers|"
    r"what remains|what(?:['’]s| is) complete|(?:its|the project['’]s) (?:status|progress))\b", re.I,
)


def lookup_project(message: str, context: Project | None = None) -> dict | None:
    message = re.sub(r"^\s*(?:hey\s+)?aion[,!:]\s*", "", message, flags=re.I)
    named_elaria = re.search(r"\b(?:elari(?:a)?|alaria|euleria)\b", message, re.I)
    named_aion = re.search(r"\baion(?: os)?\b", message, re.I)
    if not PROJECT_STATUS.search(message):
        return None
    if named_aion and named_elaria:
        return {"reply": "Which project should I look up first, AION or Elaria?", "project": None}
    if named_elaria:
        project = "elaria"
    elif named_aion:
        project = "aion"
    elif FOLLOW_UP.search(message):
        project = context
    elif re.fullmatch(r"(?:(?:show(?: me)?|what(?:['’]s| is)) (?:the )?)?(?:project|build) status[?!. ]*", message.strip(), re.I):
        project = context or "aion"
    elif re.search(r"\bwhere are we\b.*\b(building|the os|your os)\b", message, re.I):
        project = "aion"
    elif re.search(r"\bproject status\b", message, re.I):
        return {"reply": "I can look up Elaria or AION. I don't have a matching project record for that request.", "project": None}
    else:
        return None
    if not project:
        return {"reply": "Which project do you mean, Elaria or AION?", "project": None}

    name = "Elaria" if project == "elaria" else "AION"
    try:
        records = json.loads(RECORDS.read_text(encoding="utf-8")).get(project, [])
        latest = max(records, key=lambda record: date.fromisoformat(record["date"]))
        age = (date.today() - date.fromisoformat(latest["date"])).days
    except (OSError, ValueError, KeyError, TypeError):
        return {"reply": f"I don't have a usable project record for {name}. Current status is unknown.", "project": project}

    status = " This record is stale, so current status is unverified." if age > STALE_DAYS else ""
    complete = " ".join(latest["complete"]) or "The record does not list completed work."
    blockers = " ".join(latest["blockers"]) or "The record lists no blockers. Current blockers are unknown."
    return {
        "project": project,
        "reply": f"{name} — latest record {latest['date']}.{status}\n"
                 f"Source: {latest['source']}.\nComplete: {complete}\nDocumented blockers: {blockers}",
    }
