"""Preview the product dashboard offline. Only --apply contacts PostHog."""

import argparse
import getpass
import http.client
import json
import sys

NAME = "Agora Mind · Practice and feedback"
REGIONS = {"eu": "eu.posthog.com", "us": "us.posthog.com"}


def funnel(*events, screen=None):
    steps = [{"kind": "EventsNode", "event": event} for event in events]
    if screen:
        steps[0]["properties"] = [
            {"type": "event", "key": "screen", "operator": "exact", "value": [screen]}
        ]
    return {
        "kind": "InsightVizNode",
        "source": {
            "kind": "FunnelsQuery",
            "dateRange": {"date_from": "-30d"},
            "series": steps,
            "funnelsFilter": {
                "funnelWindowInterval": 1,
                "funnelWindowIntervalUnit": "day",
            },
        },
    }


def table(event, expressions):
    sql = (
        f"SELECT count() AS total, {expressions} FROM events "
        f"WHERE event = '{event}' AND distinct_id != 'anonymous' "
        "AND timestamp >= now() - INTERVAL 30 DAY"
    )
    return {
        "kind": "DataVisualizationNode",
        "display": "ActionsTable",
        "source": {"kind": "HogQLQuery", "query": sql},
    }


def insights():
    return {
        "From overview to first message": funnel(
            "screen_viewed", "attempt_started", "round_sent", screen="overview"
        ),
        "Setup to saved negotiation": funnel(
            "screen_viewed", "scenario_created", screen="setup"
        ),
        "Practice to decision": funnel(
            "attempt_started", "round_sent", "attempt_closed"
        ),
        "Decision to feedback request": funnel("attempt_closed", "feedback_requested"),
        "Sessions trying another answer": funnel("round_sent", "attempt_forked"),
        "Rounds per finished practice": table(
            "attempt_closed",
            "round(avg(toFloat(properties.rounds_used)), 2) AS mean_rounds",
        ),
        "Scripted replies": table(
            "round_sent",
            "round(100 * countIf(properties.reply_source = 'scripted') / nullIf(count(), 0), 2) AS scripted_percent",
        ),
        "Failed feedback requests": table(
            "feedback_requested",
            "round(100 * countIf(properties.result IN ('invalid', 'unavailable')) / nullIf(count(), 0), 2) AS failure_percent",
        ),
    }


def provision(request):
    """Resume a partial install. Never overwrite a manually edited insight."""
    offset = 0
    matches = []
    while True:
        page = request(f"dashboards/?limit=100&offset={offset}")
        rows = page["results"]
        matches.extend(row["id"] for row in rows if row["name"] == NAME)
        if not page.get("next") or not rows:
            break
        offset += len(rows)
    if len(matches) > 1:
        raise ValueError(
            "Multiple dashboards have this name. Resolve duplicates first."
        )
    if matches:
        dashboard_id = int(matches[0])
    else:
        dashboard_id = int(request("dashboards/", {"name": NAME})["id"])
    dashboard = request(f"dashboards/{dashboard_id}/")
    existing = {(t.get("insight") or {}).get("name") for t in dashboard["tiles"]}
    created = 0
    for name, query in insights().items():
        if name not in existing:
            request(
                "insights/",
                {"name": name, "query": query, "dashboards": [dashboard_id]},
            )
            created += 1
    return dashboard_id, created


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--region", choices=REGIONS)
    parser.add_argument("--project", type=int)
    args = parser.parse_args()
    if not args.apply:
        print(
            json.dumps(
                {"name": NAME, "insights": insights()}, indent=2, ensure_ascii=False
            )
        )
        return
    if (
        not args.region
        or not args.project
        or args.project < 1
        or not sys.stdin.isatty()
    ):
        parser.error(
            "--apply needs --region, a positive --project id and an interactive terminal"
        )
    host = REGIONS[args.region]
    token = getpass.getpass(
        f"Personal API key for {host}, project {args.project}: "
    ).strip()
    if not token or not token.isascii() or not token.isprintable():
        parser.error("Expected a personal API key")

    def request(path, data=None):
        connection = http.client.HTTPSConnection(host, timeout=20)
        try:
            connection.request(
                "GET" if data is None else "POST",
                f"/api/projects/{args.project}/{path}",
                body=None if data is None else json.dumps(data),
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
            )
            response = connection.getresponse()
            if response.status not in (200, 201):
                sys.exit(
                    f"PostHog returned HTTP {response.status} for {path}. Check region, access and project."
                )
            return json.loads(response.read())
        finally:
            connection.close()

    try:
        dashboard_id, count = provision(request)
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
        sys.exit(
            "Could not confirm the dashboard. Check the connection and project before retrying."
        )
    print(f"Dashboard {dashboard_id} ready. Added {count} insights.")


if __name__ == "__main__":
    main()
