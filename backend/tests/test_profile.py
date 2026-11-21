"""The single user's profile: name, preset avatar and an uploaded image."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.models import AVATAR_PRESETS, MAX_AVATAR_BYTES

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


def upload(client: TestClient, data: bytes, name: str = "me.png", ctype="image/png"):
    return client.put("/profile/avatar", files={"file": (name, data, ctype)})


def test_default_profile(client: TestClient) -> None:
    data = client.get("/profile").json()
    assert set(data) == {"display_name", "avatar", "has_avatar_image", "updated_at"}
    assert data["display_name"] == "You"
    assert data["avatar"] == AVATAR_PRESETS[0] == "preset-1"
    assert data["has_avatar_image"] is False
    assert data["updated_at"].endswith("Z")
    assert len(AVATAR_PRESETS) == 8


def test_profile_round_trip(client: TestClient) -> None:
    response = client.patch(
        "/profile", json={"display_name": "  Roni  ", "avatar": "preset-5"}
    )
    assert response.status_code == 200
    assert response.json()["display_name"] == "Roni"
    assert response.json()["avatar"] == "preset-5"
    assert client.get("/profile").json() == response.json()
    # An empty body changes nothing.
    assert client.patch("/profile", json={}).json() == response.json()


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"display_name": ""}, "display_name"),
        ({"display_name": "   "}, "display_name"),
        ({"display_name": "x" * 41}, "display_name"),
        ({"avatar": "preset-9"}, "avatar"),
        ({"avatar": "cat"}, "avatar"),
        ({"display_name": None}, "body"),
        ({"email": "a@b.c"}, "email"),
    ],
)
def test_profile_patch_rejects(client: TestClient, body: dict, field: str) -> None:
    response = client.patch("/profile", json=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == field
    assert client.get("/profile").json()["display_name"] == "You"


def test_choosing_upload_needs_an_image(client: TestClient) -> None:
    response = client.patch("/profile", json={"avatar": "upload"})
    assert response.status_code == 409
    assert response.json()["detail"] == "Upload an avatar image first, then choose it"


def test_no_avatar_image_is_404(client: TestClient) -> None:
    response = client.get("/profile/avatar")
    assert response.status_code == 404
    assert response.json()["detail"] == "There is no avatar image yet"


@pytest.mark.parametrize(
    ("data", "media_type"), [(PNG, "image/png"), (JPEG, "image/jpeg")]
)
def test_avatar_upload_round_trip(client: TestClient, data, media_type) -> None:
    response = upload(client, data)
    assert response.status_code == 200
    assert response.json()["avatar"] == "upload"
    assert response.json()["has_avatar_image"] is True
    image = client.get("/profile/avatar")
    assert image.status_code == 200
    assert image.headers["content-type"] == media_type
    assert image.content == data


def test_avatar_type_comes_from_the_bytes_not_the_name(client: TestClient) -> None:
    assert upload(client, JPEG, name="me.png", ctype="image/png").status_code == 200
    assert client.get("/profile/avatar").headers["content-type"] == "image/jpeg"


def test_avatar_at_the_size_limit_is_accepted(client: TestClient) -> None:
    data = PNG + b"\x00" * (MAX_AVATAR_BYTES - len(PNG))
    assert len(data) == 300 * 1024
    assert upload(client, data).status_code == 200


def test_avatar_too_large_is_422(client: TestClient) -> None:
    data = PNG + b"\x00" * (MAX_AVATAR_BYTES - len(PNG) + 1)
    response = upload(client, data)
    assert response.status_code == 422
    assert response.json()["detail"] == [
        {
            "loc": ["body", "file"],
            "msg": "That image is larger than 300 KB. Pick a smaller one.",
            "type": "avatar_too_large",
        }
    ]
    assert client.get("/profile").json()["has_avatar_image"] is False


@pytest.mark.parametrize(
    "data",
    [b"", b"GIF89a" + b"\x00" * 10, b"hello, not an image", b"\x89PNG", b"\xff\xd8"],
)
def test_avatar_not_an_image_is_422(client: TestClient, data: bytes) -> None:
    response = upload(client, data)
    assert response.status_code == 422
    [error] = response.json()["detail"]
    assert error["loc"] == ["body", "file"]
    assert error["type"] == "avatar_not_an_image"
    assert client.get("/profile").json()["avatar"] == "preset-1"


def test_avatar_upload_without_a_file_is_422(client: TestClient) -> None:
    response = client.put("/profile/avatar")
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "file"]


def test_switching_back_to_a_preset_keeps_the_image(client: TestClient) -> None:
    upload(client, PNG)
    response = client.patch("/profile", json={"avatar": "preset-3"})
    assert response.json()["has_avatar_image"] is True
    assert client.patch("/profile", json={"avatar": "upload"}).status_code == 200


def test_profile_survives_restart(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'app.db'}"
    with TestClient(create_app(url)) as client:
        client.patch("/profile", json={"display_name": "Roni"})
        upload(client, PNG)
        before = client.get("/profile").json()
    with TestClient(create_app(url)) as client:
        assert client.get("/profile").json() == before
        assert client.get("/profile/avatar").content == PNG
