"""The profile of the one user (until accounts and ownership exist).

GET and PATCH /profile for the name and the chosen avatar: a preset, or
"image:<id>" for one of the pictures the user uploaded. POST, GET and DELETE
/profile/images for those pictures (PNG or JPEG, at most 300 KB each,
recognised by their first bytes, stored as sent, at most 12).
"""

from typing import Annotated, NoReturn

from fastapi import APIRouter, File, HTTPException, Response, UploadFile, status
from sqlalchemy import Engine
from sqlmodel import Session, col, func, select

from app.db import DbSession
from app.models import (
    AVATAR_PRESETS,
    IMAGE_AVATAR,
    MAX_AVATAR_BYTES,
    MAX_PROFILE_IMAGES,
    PROFILE_ID,
    Profile,
    ProfileImage,
    ProfileImagePublic,
    ProfilePublic,
    ProfileUpdate,
    image_avatar,
    utc_now,
)

router = APIRouter(prefix="/profile", tags=["profile"])

TOO_LARGE = "That image is larger than 300 KB. Pick a smaller one."
NOT_AN_IMAGE = "That file isn't a PNG or JPEG image. Pick a .png or .jpg file."
TOO_MANY = f"A profile can have at most {MAX_PROFILE_IMAGES} pictures"
LEGACY_UPLOAD = "upload"  # the avatar id of an older database's single image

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


def _image_or_404(db: Session, image_id: int) -> ProfileImage:
    image = db.get(ProfileImage, image_id)
    if image is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Picture {image_id} not found")
    return image


def move_legacy_avatar(engine: Engine) -> None:
    """An older database kept one image on the profile row and called it
    "upload". Move it into profile_images and point the avatar at it."""
    with Session(engine) as db:
        profile = db.get(Profile, PROFILE_ID)
        if profile is None:
            return
        changed = False
        if profile.avatar_image is not None:
            image = ProfileImage(data=profile.avatar_image)
            db.add(image)
            db.flush()
            if profile.avatar == LEGACY_UPLOAD:
                profile.avatar = image_avatar(image.id)
            profile.avatar_image = None
            changed = True
        if profile.avatar == LEGACY_UPLOAD:  # "upload" with no image left
            profile.avatar = AVATAR_PRESETS[0]
            changed = True
        if changed:
            db.add(profile)
            db.commit()


@router.get("", response_model=ProfilePublic)
def read_profile(db: DbSession) -> ProfilePublic:
    return ProfilePublic.model_validate(get_profile(db))


@router.patch("", response_model=ProfilePublic)
def update_profile(payload: ProfileUpdate, db: DbSession) -> ProfilePublic:
    profile = get_profile(db)
    if payload.avatar is not None and payload.avatar.startswith(IMAGE_AVATAR):
        image_id = int(payload.avatar.removeprefix(IMAGE_AVATAR))
        if db.get(ProfileImage, image_id) is None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"There is no picture {image_id}; upload it first",
            )
    changes = payload.model_dump(exclude_unset=True)
    if changes:
        profile.sqlmodel_update(changes | {"updated_at": utc_now()})
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return ProfilePublic.model_validate(profile)


@router.post(
    "/images",
    response_model=ProfileImagePublic,
    status_code=status.HTTP_201_CREATED,
)
def add_image(file: Annotated[UploadFile, File()], db: DbSession) -> ProfileImagePublic:
    """Store a picture. It does not become the avatar until it is chosen."""
    data = file.file.read(MAX_AVATAR_BYTES + 1)
    if len(data) > MAX_AVATAR_BYTES:
        _file_error(TOO_LARGE, "avatar_too_large")
    if image_type(data) is None:
        _file_error(NOT_AN_IMAGE, "avatar_not_an_image")
    count = db.exec(select(func.count()).select_from(ProfileImage)).one()
    if count >= MAX_PROFILE_IMAGES:
        raise HTTPException(status.HTTP_409_CONFLICT, TOO_MANY)
    image = ProfileImage(data=data)
    db.add(image)
    db.commit()
    db.refresh(image)
    return ProfileImagePublic.model_validate(image)


@router.get("/images", response_model=list[ProfileImagePublic])
def list_images(db: DbSession) -> list[ProfileImagePublic]:
    images = db.exec(select(ProfileImage).order_by(col(ProfileImage.id))).all()
    return [ProfileImagePublic.model_validate(image) for image in images]


@router.get(
    "/images/{image_id}",
    response_class=Response,
    responses={
        200: {"content": {"image/png": {}, "image/jpeg": {}}},
        404: {"description": "Picture not found"},
    },
)
def read_image(image_id: int, db: DbSession) -> Response:
    image = _image_or_404(db, image_id)
    media_type = image_type(image.data) or "application/octet-stream"
    return Response(image.data, media_type=media_type)


@router.delete("/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_image(image_id: int, db: DbSession) -> None:
    """Remove a picture. If it was the avatar, the first preset is."""
    image = _image_or_404(db, image_id)
    profile = get_profile(db)
    if profile.avatar == image_avatar(image_id):
        profile.avatar = AVATAR_PRESETS[0]
        profile.updated_at = utc_now()
        db.add(profile)
    db.delete(image)
    db.commit()
