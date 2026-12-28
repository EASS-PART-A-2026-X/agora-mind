"""Exercise the Gemini overlay on the e2e stack only.

    uv run python -m evals.smoke_gemini_fallback
    uv run python -m evals.smoke_gemini_fallback --primary

Uses fictional records and deletes exactly those records, even on failure.
Never accepts another URL or writes to the default backend port.
"""

import argparse
import json
from time import monotonic
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE_URL = "http://localhost:8100"


def call(method: str, path: str, body=None):
    payload = json.dumps(body).encode() if body is not None else None
    request = Request(
        BASE_URL + path,
        data=payload,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    started = monotonic()
    with urlopen(request, timeout=150) as response:
        raw = response.read()
    print(f"{method} {path}: {monotonic() - started:.2f} s", flush=True)
    return json.loads(raw) if raw else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--primary", action="store_true", help="Require Gemini, not quota fallback"
    )
    args = parser.parse_args()
    health = call("GET", "/health")
    model = health["ai_service"]["model"]
    expected = (
        model and model.startswith("google:") and "flash-lite" in model.lower()
        if args.primary
        else model and model.startswith("ollama:") and "gemma" in model.lower()
    )
    if not expected:
        raise SystemExit(
            "Unexpected model on port 8100; refusing writes. "
            "Use --primary for Gemini or cloud budget zero for Gemma fallback."
        )
    scenario_id = attempt_id = None
    try:
        scenario = call(
            "POST",
            "/scenarios",
            {
                "title": "E2E Gemini smoke — fictional salary talk",
                "kind": "JOB_TERMS",
                "counterpart": "my manager",
                "counterpart_role": "Engineering manager",
                "context": (
                    "A fictional practice conversation about "
                    "additional responsibilities."
                ),
                "difficulty": "EASY",
                "items": [
                    {
                        "name": "Salary",
                        "unit": "CURRENCY",
                        "direction": "MORE",
                        "start_value": 18000,
                        "walk_away_value": 19000,
                        "target_value": 21000,
                    }
                ],
            },
        )
        scenario_id = scenario["id"]
        attempt = call("POST", f"/scenarios/{scenario_id}/attempts")
        attempt_id = attempt["id"]
        for number, message in enumerate(
            [
                "I'd like to discuss my salary because I'm now covering "
                "the team lead work.",
                "I redesigned our release checks and cut deployment time in half, "
                "so I'd like my pay to reflect that work.",
            ],
            start=1,
        ):
            rnd = call(
                "POST", f"/attempts/{attempt_id}/rounds", {"user_message": message}
            )
            assert rnd["number"] == number
            assert rnd["counterpart_message"] and rnd["reply_source"] == "ai"
            assert len(rnd["counterpart_offer"]) == 1
            if number == 2:
                assert rnd["assessment"] == "assessed"
                assert rnd["argument_strength"] in {"STRONG", "FAIR", "WEAK"}
            print(f"Counterpart: {rnd['counterpart_message']}", flush=True)
        saved = call("GET", f"/attempts/{attempt_id}")
        assert saved["rounds_used"] == 2
        call("POST", f"/attempts/{attempt_id}/close", {"outcome": "DEAL"})
        feedback = call("POST", f"/attempts/{attempt_id}/feedback")
        assert feedback["model"] == model
        assert call("GET", "/health")["ai_service"]["model"] == model
        assert [r["number"] for r in feedback["rounds"]] == [1, 2]
        assert call("GET", f"/attempts/{attempt_id}/feedback") == feedback
        for row in feedback["rounds"]:
            print(
                f"Coach round {row['number']} ({row['tactic']}): {row['note']}",
                flush=True,
            )
        print(f"Coach next try: {feedback['next_try']}", flush=True)
        print(f"Real reply, assessment and saved feedback passed through {model}.")
    finally:
        # Only IDs created by this run; never search/delete matching titles.
        if attempt_id is not None:
            call("DELETE", f"/attempts/{attempt_id}")
            print(f"Deleted test attempt {attempt_id}.", flush=True)
        if scenario_id is not None:
            call("DELETE", f"/scenarios/{scenario_id}")
            print(f"Deleted test scenario {scenario_id}.", flush=True)
            try:
                call("GET", f"/scenarios/{scenario_id}")
            except HTTPError as exc:
                if exc.code != 404:
                    raise
            else:
                raise AssertionError("Test scenario was not removed")


if __name__ == "__main__":
    main()
