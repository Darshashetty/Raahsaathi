# Mock integration data (Member 3 testing only)

Hand-written JSON payloads simulating what Member 1 (detection) and
Member 2 (tracking/distance) will eventually send to the Member 3
backend. **No real YOLO detection or tracking exists in this repo
yet** — these mocks let the backend be developed and tested
independently in the meantime.

- `scenarios.json` — named scenarios, each with `endpoint`, `payload`
  (the exact JSON posted to the API), `expected_status`, and optional
  subset expectations (`expected` per detection, `expected_frame`).
- `__init__.py` — `load_scenarios()` / `get_scenario(name)` loader.
- Consumed by `tests/test_mock_scenarios.py`, which posts every
  scenario through the real FastAPI app and asserts the risk JSON.

To add a scenario: append an entry to `scenarios.json` following the
existing shape. Keep timestamps on one shared relative clock per
payload (see `docs/member-integration-contract.md`).

Run: `.\venv\Scripts\python.exe -m pytest tests\test_mock_scenarios.py -q`
