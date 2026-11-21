"""The profile of the one user (until accounts and ownership exist).

GET and PATCH /profile for the name and the chosen avatar; PUT and GET
/profile/avatar for an uploaded image (PNG or JPEG, at most 300 KB, recognised
by its first bytes, stored as sent).
"""

from typing import Annotated, NoReturn

from fastapi import APIRouter, File, HTTPException, Response, UploadFile, status
from sqlmodel import Session

from app.db import DbSession
from app.models import (
    AVATAR_UPLOAD,
    MAX_AVATAR_BYTES,
    PROFILE_ID,
    Profile,
    ProfilePublic,
    ProfileUpdate,
    utc_now,
)

router = APIRouter(prefix="/profile", tags=["profile"])

NO_IMAGE = "There is no avatar image yet"
UPLOAD_FIRST = "Upload an avatar image first, then choose it"
TOO_LARGE = "That image is larger than 300 KB. Pick a smaller one."
NOT_AN_IMAGE = "That file isn't a PNG or JPEG image. Pick a .png or .jpg file."

# First bytes of each accepted format, and the media type it is served with.
MAGIC: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)


def _file_error(msg: str, error_type: str) -> NoReturn:
    raise HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        [{"loc": ["body", "file"], "msg": msg, "type": error_type}],
    )


def image_type(data: bytes) -> str | None:
    """ "image/png" or "image/jpeg" from the first bytes, or None."""
    for magic, media_type in MAGIC:
        if data.startswith(magic):
            return media_type
    return None


def get_profile(db: Session) -> Profile:
    """The profile row, created with its defaults on first use."""
    profile = db.get(Profile, PROFILE_ID)
    if profile is None:
        profile = Profile(id=PROFILE_ID)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def _to_public(profile: Profile) -> ProfilePublic:
    return ProfilePublic.model_validate(
        {**profile.model_dump(), "has_avatar_image": profile.avatar_image is not None}
    )


@router.get("", response_model=ProfilePublic)
def read_profile(db: DbSession) -> ProfilePublic:
    return _to_public(get_profile(db))


@router.patch("", response_model=ProfilePublic)
def update_profile(payload: ProfileUpdate, db: DbSession) -> ProfilePublic:
    profile = get_profile(db)
    if payload.avatar == AVATAR_UPLOAD and profile.avatar_image is None:
        raise HTTPException(status.HTTP_409_CONFLICT, UPLOAD_FIRST)
    changes = payload.model_dump(exclude_unset=True)
    if changes:
        profile.sqlmodel_update(changes | {"updated_at": utc_now()})
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return _to_public(profile)


@router.put("/avatar", response_model=ProfilePublic)
def upload_avatar(file: Annotated[UploadFile, File()], db: DbSession) -> ProfilePublic:
    """Store the image and make it the avatar."""
    data = file.file.read(MAX_AVATAR_BYTES + 1)
    if len(data) > MAX_AVATAR_BYTES:
        _file_error(TOO_LARGE, "avatar_too_large")
    if image_type(data) is None:
        _file_error(NOT_AN_IMAGE, "avatar_not_an_image")
    profile = get_profile(db)
    profile.avatar_image = data
    profile.avatar = AVATAR_UPLOAD
    profile.updated_at = utc_now()
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return _to_public(profile)


@router.get(
    "/avatar",
    response_class=Response,
    responses={
        200: {"content": {"image/png": {}, "image/jpeg": {}}},
        404: {"description": NO_IMAGE},
    },
)
def read_avatar(db: DbSession) -> Response:
    profile = get_profile(db)
    if profile.avatar_image is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NO_IMAGE)
    media_type = image_type(profile.avatar_image) or "application/octet-stream"
    return Response(profile.avatar_image, media_type=media_type)
