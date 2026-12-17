"""Overview and history use bounded queries and retain the existing read contracts."""

from contextlib import contextmanager

from sqlalchemy import event

from tests.conftest import scenario_body
from tests.test_attempts import DEAL, NO_DEAL, add_rounds, close, new_attempt


@contextmanager
def select_queries(client):
    """Count database reads instead of asserting machine-specific timings."""
    engine = client.app.state.engine
    queries = []

    def record(_conn, _cursor, statement, _params, _ctx, _many):
        if statement.lstrip().upper().startswith("SELECT"):
            queries.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield queries
    finally:
        event.remove(engine, "before_cursor_execute", record)


def test_overview_matches_individual_reads_and_latest_active_try(client, scenario):
    sid = scenario["id"]
    new_attempt(client, sid)
    latest = new_attempt(client, sid)["id"]
    deal = new_attempt(client, sid)["id"]
    add_rounds(client, deal, 2, tag="Private message")
    assert close(client, deal, DEAL).status_code == 200
    new = client.post("/scenarios", json=scenario_body(title="Other talk")).json()
    other = new_attempt(client, new["id"])["id"]
    assert close(client, other, NO_DEAL).status_code == 200

    page = client.get("/scenarios?include_summary=true")
    assert page.status_code == 200
    assert "hidden_limit" not in page.text
    assert "Private message" not in page.text
    assert "gap_to_limit" not in page.text
    regular = client.get("/scenarios").json()
    for row, original in zip(page.json(), regular, strict=True):
        summary = row.pop("summary")
        assert summary == client.get(f"/scenarios/{row['id']}/summary").json()
        assert row.pop("latest_active_attempt_id") == (
            latest if row["id"] == sid else None
        )
        assert row == original
        if row["id"] == sid:
            assert summary["steps"]["practised"]
            assert (summary["tries"], summary["closed_tries"]) == (3, 1)
            assert all(b["value"] is not None for b in summary["best"])
        elif row["id"] == new["id"]:
            assert not summary["steps"]["practised"]
            assert (summary["tries"], summary["closed_tries"]) == (1, 1)
            assert all(b["value"] is None for b in summary["best"])

    one = client.get("/scenarios?include_summary=true&offset=1&limit=1")
    assert one.json() == page.json()[1:2]
    assert client.get("/scenarios?include_summary=true&offset=100").json() == []


def test_history_results_only_for_closed_tries_on_requested_page(client, scenario):
    sid = scenario["id"]
    active = new_attempt(client, sid)["id"]
    add_rounds(client, active, 1)
    deal = new_attempt(client, sid)["id"]
    add_rounds(client, deal, 2)
    assert close(client, deal, DEAL).status_code == 200
    other = new_attempt(client, client.get("/scenarios").json()[-1]["id"])["id"]
    assert close(client, other, NO_DEAL).status_code == 200
    walked = new_attempt(client, sid)["id"]
    assert close(client, walked, NO_DEAL).status_code == 200

    assert client.get(f"/attempts/{active}/outcome").status_code == 409
    response = client.get("/attempts?include_results=true")
    assert response.status_code == 200
    assert "hidden_limit" not in response.text
    assert "target_was_reachable" not in response.text
    rows = response.json()
    assert [row["id"] for row in rows] == [active, deal, other, walked]
    original = client.get("/attempts").json()
    assert rows[0] == original[0]
    assert "results" not in rows[0]
    fields = {
        "item_id",
        "name",
        "unit",
        "unit_label",
        "agreed",
        "above_floor",
        "verdict",
        "gap_to_limit",
    }
    for row, previous in zip(rows[1:], original[1:], strict=True):
        outcome = client.get(f"/attempts/{row['id']}/outcome").json()
        assert row.pop("results") == [
            {key: term[key] for key in fields} for term in outcome
        ]
        assert row == previous
    filtered = client.get(
        f"/attempts?include_results=true&scenario_id={sid}&offset=1&limit=2"
    )
    assert filtered.json() == [response.json()[i] for i in (1, 3)]
    assert client.get("/attempts?include_results=true&scenario_id=999").json() == []


def test_overview_and_history_query_counts_are_bounded(client, scenario):
    for i in range(9):
        client.post("/scenarios", json=scenario_body(title=f"Meeting {i}"))
        aid = new_attempt(client, scenario["id"])["id"]
        add_rounds(client, aid, 1)
        assert close(client, aid, DEAL).status_code == 200

    for url, limit in (
        ("/scenarios?include_summary=true", 6),
        ("/attempts?include_results=true", 5),
    ):
        with select_queries(client) as one:
            assert len(client.get(f"{url}&limit=1").json()) == 1
        with select_queries(client) as many:
            assert len(client.get(f"{url}&limit=100").json()) >= 9
        assert 0 < len(one) == len(many) <= limit
