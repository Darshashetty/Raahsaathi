"""Mock Member 1/2 integration data for Member 3 backend testing.

This package contains hand-written JSON payloads (scenarios.json)
simulating the future output of Member 1's detection module and
Member 2's tracking/distance module. It implements NO detection
and NO tracking itself -- it is test data plus a tiny loader, kept
deliberately separate from backend/ so the Member 3 danger-scoring
logic never depends on mock code.

Backend contract: docs/member-integration-contract.md
"""

import json
from pathlib import Path

SCENARIOS_PATH = Path(__file__).with_name("scenarios.json")


def load_scenarios() -> list[dict]:
    """Load all mock scenarios (each: name, endpoint, payload,
    expected_status, optional expected / expected_frame subsets)."""
    with SCENARIOS_PATH.open(encoding="utf-8") as fh:
        return json.load(fh)["scenarios"]


def get_scenario(name: str) -> dict:
    """Return one scenario by name, or raise KeyError."""
    for scenario in load_scenarios():
        if scenario["name"] == name:
            return scenario
    raise KeyError(f"unknown mock scenario: {name!r}")
