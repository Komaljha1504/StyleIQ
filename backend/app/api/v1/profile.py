from __future__ import annotations

from fastapi import APIRouter, Response

from app.core.deps import CurrentUser, DbSession
from app.schemas.profile import BodyMeasurements, ProfileOut, ProfileUpdate, TaxonomyOut
from app.services import profile_service

router = APIRouter(tags=["profile"])


@router.get("/profile", response_model=ProfileOut)
def get_profile(user: CurrentUser, db: DbSession) -> ProfileOut:
    return profile_service.get_profile(db, user)


@router.patch("/profile", response_model=ProfileOut)
def update_profile(user: CurrentUser, db: DbSession, body: ProfileUpdate) -> ProfileOut:
    return profile_service.update_profile(db, user, body)


@router.get("/profile/body-measurements")
def get_measurements(user: CurrentUser, db: DbSession) -> dict[str, object]:
    return {"measurements": profile_service.get_body_measurements(db, user)}


@router.put("/profile/body-measurements", status_code=204)
def put_measurements(user: CurrentUser, db: DbSession, body: BodyMeasurements) -> Response:
    profile_service.save_body_measurements(db, user, body)
    return Response(status_code=204)


@router.delete("/profile/body-measurements", status_code=204)
def delete_measurements(user: CurrentUser, db: DbSession) -> Response:
    profile_service.delete_body_measurements(db, user)
    return Response(status_code=204)


@router.get("/taxonomy", response_model=TaxonomyOut)
def taxonomy() -> TaxonomyOut:
    return profile_service.taxonomy()
