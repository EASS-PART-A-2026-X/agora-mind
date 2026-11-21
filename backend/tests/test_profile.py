"""The single user's profile: name, avatar (a preset or one of the uploaded
pictures) and the pictures themselves (R8: up to 12, by id)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import make_engine
from app.main import create_app
from app.models import AVATAR_PRESETS, MAX_AVATAR_BYTES, MAX_PROFILE_IMAGES

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


def upload(client: TestClient, data: bytes, name: str = "me.png", ctype="image/png"):
    return client.post("/profile/images", files={"file": (name, data, ctype)})


def test_default_profile(client: TestClient) -> None:
    data = client.get("/profile").json()
    assert set(data) == {"display_name", "avatar", "updated_at"}
    assert data["display_name"] == "You"
    assert data["avatar"] == AVATAR_PRESETS[0] == "preset-1"
    assert data["updated_at"].endswith("Z")
    assert len(AVATAR_PRESETS) == 8
    assert client.get("/profile/images").json() == []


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
        ({"avatar": "upload"}, "avatar"),  # the old single-image id is gone
        ({"avatar": "image:"}, "avatar"),
        ({"avatar": "image:0"}, "avatar"),
        ({"avatar": "image:01"}, "avatar"),
        ({"avatar": "image:-1"}, "avatar"),
        ({"avatar": "image:1.5"}, "avatar"),
        ({"display_name": None}, "body"),
        ({"email": "a@b.c"}, "email"),
    ],
)
def test_profile_patch_rejects(client: TestClient, body: dict, field: str) -> None:
    response = client.patch("/profile", json=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == field
    assert client.get("/profile").json()["display_name"] == "You"


def test_choosing_a_picture_that_does_not_exist_is_409(client: TestClient) -> None:
    response = client.patch("/profile", json={"avatar": "image:7"})
    assert response.status_code == 409
    assert response.json()["detail"] == "There is no picture 7; upload it first"
    assert client.get("/profile").json()["avatar"] == "preset-1"


def test_unknown_picture_is_404(client: TestClient) -> None:
    for response in (
        client.get("/profile/images/3"),
        client.delete("/profile/images/3"),
    ):
        assert response.status_code == 404
        assert response.json()["detail"] == "Picture 3 not found"


@pytest.mark.parametrize(
    ("data", "media_type"), [(PNG, "image/png"), (JPEG, "image/jpeg")]
)
def test_picture_upload_round_trip(client: TestClient, data, media_type) -> None:
    response = upload(client, data)
    assert response.status_code == 201
    picture = response.json()
    assert set(picture) == {"id", "created_at"}
    assert picture["created_at"].endswith("Z")
    # Uploading does not choose it.
    assert client.get("/profile").json()["avatar"] == "preset-1"
    assert client.get("/profile/images").json() == [picture]
    image = client.get(f"/profile/images/{picture['id']}")
    assert image.status_code == 200
    assert image.headers["content-type"] == media_type
    assert image.content == data


def test_choose_an_uploaded_picture(client: TestClient) -> None:
    image_id = upload(client, PNG).json()["id"]
    response = client.patch("/profile", json={"avatar": f"image:{image_id}"})
    assert response.status_code == 200
    assert response.json()["avatar"] == f"image:{image_id}"


def test_pictures_are_listed_by_id(client: TestClient) -> None:
    ids = [upload(client, data).json()["id"] for data in (PNG, JPEG, PNG)]
    assert [p["id"] for p in client.get("/profile/images").json()] == sorted(ids)


def test_picture_type_comes_from_the_bytes_not_the_name(client: TestClient) -> None:
    image_id = upload(client, JPEG, name="me.png", ctype="image/png").json()["id"]
    image = client.get(f"/profile/images/{image_id}")
    assert image.headers["content-type"] == "image/jpeg"


def test_picture_at_the_size_limit_is_accepted(client: TestClient) -> None:
    data = PNG + b"\x00" * (MAX_AVATAR_BYTES - len(PNG))
    assert len(data) == 300 * 1024
    assert upload(client, data).status_code == 201


def test_picture_too_large_is_422(client: TestClient) -> None:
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
    assert client.get("/profile/images").json() == []


@pytest.mark.parametrize(
    "data",
    [b"", b"GIF89a" + b"\x00" * 10, b"hello, not an image", b"\x89PNG", b"\xff\xd8"],
)
def test_picture_not_an_image_is_422(client: TestClient, data: bytes) -> None:
    response = upload(client, data)
    assert response.status_code == 422
    [error] = response.json()["detail"]
    assert error["loc"] == ["body", "file"]
    assert error["type"] == "avatar_not_an_image"
    assert client.get("/profile/images").json() == []


def test_picture_upload_without_a_file_is_422(client: TestClient) -> None:
    response = client.post("/profile/images")
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "file"]


def test_the_thirteenth_picture_is_409(client: TestClient) -> None:
    assert MAX_PROFILE_IMAGES == 12
    for _ in range(12):
        assert upload(client, PNG).status_code == 201
    response = upload(client, PNG)
    assert response.status_code == 409
    assert response.json()["detail"] == "A profile can have at most 12 pictures"
    assert len(client.get("/profile/images").json()) == 12
    # The file is checked before the count: a bad file is still a 422.
    assert upload(client, b"not an image").status_code == 422
    # Deleting one makes room again.
    first = client.get("/profile/images").json()[0]["id"]
    assert client.delete(f"/profile/images/{first}").status_code == 204
    assert upload(client, PNG).status_code == 201


def test_deleting_the_chosen_picture_falls_back_to_the_default(
    client: TestClient,
) -> None:
    image_id = upload(client, PNG).json()["id"]
    client.patch("/profile", json={"avatar": f"image:{image_id}"})
    response = client.delete(f"/profile/images/{image_id}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get("/profile").json()["avatar"] == "preset-1"
    assert client.get(f"/profile/images/{image_id}").status_code == 404
    assert client.get("/profile/images").json() == []


def test_deleting_another_picture_keeps_the_choice(client: TestClient) -> None:
    chosen = upload(client, PNG).json()["id"]
    other = upload(client, JPEG).json()["id"]
    client.patch("/profile", json={"avatar": f"image:{chosen}"})
    client.delete(f"/profile/images/{other}")
    assert client.get("/profile").json()["avatar"] == f"image:{chosen}"
    client.patch("/profile", json={"avatar": "preset-4"})
    client.delete(f"/profile/images/{chosen}")
    assert client.get("/profile").json()["avatar"] == "preset-4"


def test_switching_to_a_preset_keeps_the_pictures(client: TestClient) -> None:
    image_id = upload(client, PNG).json()["id"]
    client.patch("/profile", json={"avatar": f"image:{image_id}"})
    client.patch("/profile", json={"avatar": "preset-3"})
    assert len(client.get("/profile/images").json()) == 1
    response = client.patch("/profile", json={"avatar": f"image:{image_id}"})
    assert response.status_code == 200


def test_profile_and_pictures_survive_restart(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'app.db'}"
    with TestClient(create_app(url)) as client:
        client.patch("/profile", json={"display_name": "Roni"})
        image_id = upload(client, PNG).json()["id"]
        client.patch("/profile", json={"avatar": f"image:{image_id}"})
        before = client.get("/profile").json()
    with TestClient(create_app(url)) as client:
        assert client.get("/profile").json() == before
        assert client.get(f"/profile/images/{image_id}").content == PNG


@pytest.mark.parametrize(
    ("avatar", "image", "expected"),
    [
        ("upload", PNG, "image:1"),  # the image becomes picture 1, still chosen
        ("preset-6", PNG, "preset-6"),  # moved, but not chosen
        ("upload", None, "preset-1"),  # "upload" without an image
    ],
)
def test_an_older_single_avatar_image_is_moved(
    tmp_path: Path, avatar: str, image: bytes | None, expected: str
) -> None:
    url = f"sqlite:///{tmp_path / 'app.db'}"
    with TestClient(create_app(url)) as client:
        client.get("/profile")  # creates the row
    engine = make_engine(url)
    try:
        with engine.begin() as conn:  # the row as an R7 database had it
            conn.execute(
                text("UPDATE profile SET avatar = :avatar, avatar_image = :image"),
                {"avatar": avatar, "image": image},
            )
    finally:
        engine.dispose()
    for _ in range(2):  # a second start moves nothing again
        with TestClient(create_app(url)) as client:
            assert client.get("/profile").json()["avatar"] == expected
            pictures = client.get("/profile/images").json()
            assert len(pictures) == (1 if image else 0)
            if image:
                assert client.get("/profile/images/1").content == image
