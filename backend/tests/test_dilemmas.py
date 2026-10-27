import pytest
from fastapi.testclient import TestClient

from app.seed import SEED_DILEMMAS

VALID = {"title": "A title", "prompt": "A prompt", "category": "ethics"}


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_seed_dilemmas_present(client: TestClient) -> None:
    response = client.get("/dilemmas")
    assert response.status_code == 200
    titles = [d["title"] for d in response.json()]
    assert titles == [d["title"] for d in SEED_DILEMMAS]


def test_create_and_read_dilemma(client: TestClient) -> None:
    created = client.post("/dilemmas", json=VALID)
    assert created.status_code == 201
    body = created.json()
    assert body["id"] > 0
    assert {k: body[k] for k in VALID} == VALID

    fetched = client.get(f"/dilemmas/{body['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == body


def test_create_strips_whitespace(client: TestClient) -> None:
    response = client.post("/dilemmas", json={**VALID, "title": "  Padded  "})
    assert response.status_code == 201
    assert response.json()["title"] == "Padded"


def test_title_of_120_chars_is_accepted(client: TestClient) -> None:
    response = client.post("/dilemmas", json={**VALID, "title": "x" * 120})
    assert response.status_code == 201


@pytest.mark.parametrize(
    "payload",
    [
        {**VALID, "title": ""},
        {**VALID, "title": "   "},
        {**VALID, "title": "x" * 121},
        {**VALID, "prompt": ""},
        {**VALID, "prompt": "  \n "},
        {**VALID, "category": ""},
        {"title": "Missing fields"},
        {**VALID, "id": 999},
        {**VALID, "title": 123},
    ],
    ids=[
        "empty-title",
        "blank-title",
        "title-too-long",
        "empty-prompt",
        "blank-prompt",
        "empty-category",
        "missing-fields",
        "client-set-id",
        "non-string-title",
    ],
)
def test_create_invalid_dilemma_returns_422(client: TestClient, payload: dict) -> None:
    assert client.post("/dilemmas", json=payload).status_code == 422


def test_update_dilemma_partial(client: TestClient, dilemma: dict) -> None:
    response = client.patch(f"/dilemmas/{dilemma['id']}", json={"title": "New title"})
    assert response.status_code == 200
    assert response.json() == {**dilemma, "title": "New title"}
    assert client.get(f"/dilemmas/{dilemma['id']}").json()["title"] == "New title"


@pytest.mark.parametrize(
    "payload",
    [
        {"title": ""},
        {"title": "x" * 121},
        {"prompt": " "},
        {"title": None},
        {"unknown": "x"},
    ],
    ids=[
        "empty-title",
        "title-too-long",
        "blank-prompt",
        "null-title",
        "unknown-field",
    ],
)
def test_update_invalid_dilemma_returns_422(
    client: TestClient, dilemma: dict, payload: dict
) -> None:
    assert client.patch(f"/dilemmas/{dilemma['id']}", json=payload).status_code == 422


def test_delete_dilemma(client: TestClient, dilemma: dict) -> None:
    response = client.delete(f"/dilemmas/{dilemma['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/dilemmas/{dilemma['id']}").status_code == 404


def test_delete_dilemma_with_sessions_returns_409(
    client: TestClient, dilemma: dict
) -> None:
    client.post("/sessions", json={"dilemma_id": dilemma["id"], "thesis": "Yes."})
    assert client.delete(f"/dilemmas/{dilemma['id']}").status_code == 409
    assert client.get(f"/dilemmas/{dilemma['id']}").status_code == 200


@pytest.mark.parametrize("method", ["get", "patch", "delete"])
def test_missing_dilemma_returns_404(client: TestClient, method: str) -> None:
    kwargs = {"json": {"title": "x"}} if method == "patch" else {}
    assert client.request(method, "/dilemmas/9999", **kwargs).status_code == 404


def test_non_integer_id_returns_422(client: TestClient) -> None:
    assert client.get("/dilemmas/abc").status_code == 422
