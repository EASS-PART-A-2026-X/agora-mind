"""Exercise the Render image only in agora-e2e, cleaning every created record."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = [
    "docker",
    "compose",
    "-p",
    "agora-e2e",
    "-f",
    "compose.yaml",
    "-f",
    "compose.e2e.yaml",
    "-f",
    "compose.model.yaml",
    "-f",
    "deploy/render/compose.e2e.yaml",
]

SMOKE = r"""
import json
import urllib.request
import uuid

http = urllib.request.build_opener(urllib.request.ProxyHandler({}))

def request(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        'http://127.0.0.1:8000' + path, data=data, method=method,
        headers={'Content-Type': 'application/json'},
    )
    with http.open(req, timeout=150) as response:
        content = response.read()
        return json.loads(content) if content else None

scenario = None
attempts = []
try:
    health = request('GET', '/health')
    assert health['ai_service']['available'], health
    scenario = request('POST', '/scenarios', {
        'title': 'Render E2E ' + uuid.uuid4().hex[:8],
        'kind': 'FREELANCE', 'counterpart': 'Fictional client',
        'difficulty': 'EASY',
        'items': [{'name': 'Day rate', 'unit': 'CURRENCY', 'direction': 'MORE',
                   'start_value': 1000, 'target_value': 1500, 'walk_away_value': 1200}],
    })
    attempt = request('POST', f"/scenarios/{scenario['id']}/attempts")
    attempts.append(attempt['id'])
    path = f"/attempts/{attempt['id']}"
    opening = request('POST', path + '/rounds',
                      {'user_message': 'Thanks for meeting to discuss the website project.'})
    assert opening['reply_source'] == 'ai' and opening['counterpart_message']
    second = request('POST', path + '/rounds', {
        'user_message': 'I can include monthly maintenance in exchange for a higher day rate.',
    })
    assert second['assessment'] == 'assessed'
    assert second['reply_source'] == 'ai' and second['counterpart_offer']
    fork = request('POST', path + '/fork', {
        'from_round': 2,
        'user_message': 'My portfolio includes three websites for businesses in your industry.',
    })
    attempts.append(fork['id'])
    assert fork['parent_attempt_id'] == attempt['id']
    request('POST', path + '/close', {'outcome': 'DEAL'})
    outcome = request('GET', path + '/outcome')
    assert outcome and outcome[0]['agreed'] is not None
    feedback = request('POST', path + '/feedback')
    assert [turn['number'] for turn in feedback['rounds']] == [1, 2]
    assert feedback['strengths'] and feedback['next_try']
    print('Render image: rounds, assessment, fork, close, outcome and AI feedback passed.')
finally:
    for aid in reversed(attempts):
        request('DELETE', f'/attempts/{aid}')
    if scenario is not None:
        request('DELETE', f"/scenarios/{scenario['id']}")
    print('Deleted every scenario and attempt created by this check.')
"""


if __name__ == "__main__":
    port = subprocess.check_output(
        [*COMPOSE, "port", "render-demo", "10000"], cwd=ROOT, text=True
    ).strip()
    if port != "127.0.0.1:8602":
        raise SystemExit("Refusing to test anything except the isolated Render image")
    filesystem = subprocess.check_output(
        [*COMPOSE, "exec", "-T", "render-demo", "stat", "-f", "-c", "%T", "/app/data"],
        cwd=ROOT,
        text=True,
    ).strip()
    if filesystem != "tmpfs":
        raise SystemExit(
            "Refusing to create records without a disposable tmpfs database"
        )
    subprocess.run(
        [*COMPOSE, "exec", "-T", "render-demo", "/app/backend/.venv/bin/python", "-"],
        input=SMOKE,
        cwd=ROOT,
        text=True,
        check=True,
    )
