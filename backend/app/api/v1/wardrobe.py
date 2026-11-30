from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy import select

from app.core.config import get_settings
from app.core.deps import CurrentUser, DbSession, user_rate_limit
from app.core.errors import NotFoundError, ValidationAppError
from app.integrations.storage import get_storage
from app.models import ClothingImage, Job
from app.schemas.wardrobe import ItemList, ItemOut, ItemUpdate, JobOut, SearchQuery, SimilarItem, UploadResult
from app.services import wardrobe_service

router = APIRouter(tags=["wardrobe"])
upload_limit = Depends(user_rate_limit("upload", "rate_limit_upload_per_hour", 3600))


@router.post("/wardrobe/items/upload", response_model=UploadResult, status_code=201, dependencies=[upload_limit])
async def upload(
    user: CurrentUser, db: DbSession, files: list[UploadFile] = File(...), split_multiple: bool = Form(False)
) -> UploadResult:
    settings = get_settings()
    payloads: list[tuple[str, bytes]] = []
    for f in files:
        data = await f.read(settings.max_upload_bytes + 1)  # bounded read: never buffer more than the limit
        payloads.append((f.filename or "image", data))
    outcome = wardrobe_service.upload_items(db, user, payloads, split_multiple)
    return UploadResult(items=[wardrobe_service.item_out(i) for i in outcome.items], rejected=outcome.rejected)


@router.get("/wardrobe/items", response_model=ItemList)
def list_items(
    user: CurrentUser,
    db: DbSession,
    q: str | None = None,
    category: str | None = None,
    subcategory: str | None = None,
    color: str | None = None,
    pattern: str | None = None,
    style: str | None = None,
    occasion: str | None = None,
    status: str | None = None,
    favorite: bool | None = None,
    sort: str = "newest",
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> ItemList:
    query = SearchQuery(
        q=q,
        category=category,
        subcategory=subcategory,
        color=color,
        pattern=pattern,
        style=style,
        occasion=occasion,
        status=status,
        favorite=favorite,
        sort=sort,
        limit=limit,  # type: ignore[arg-type]
        offset=offset,
    )
    items, total = wardrobe_service.list_items(db, user, query)
    return ItemList(items=[wardrobe_service.item_out(i) for i in items], total=total)


@router.get("/wardrobe/items/{item_id}", response_model=ItemOut)
def get_item(user: CurrentUser, db: DbSession, item_id: uuid.UUID) -> ItemOut:
    return wardrobe_service.item_out(wardrobe_service.get_item(db, user, item_id))


@router.patch("/wardrobe/items/{item_id}", response_model=ItemOut)
def update_item(user: CurrentUser, db: DbSession, item_id: uuid.UUID, body: ItemUpdate) -> ItemOut:
    item = wardrobe_service.get_item(db, user, item_id)
    return wardrobe_service.item_out(wardrobe_service.update_item(db, user, item, body))


@router.delete("/wardrobe/items/{item_id}", status_code=204)
def delete_item(user: CurrentUser, db: DbSession, item_id: uuid.UUID) -> Response:
    wardrobe_service.delete_item(db, user, wardrobe_service.get_item(db, user, item_id))
    return Response(status_code=204)


@router.post("/wardrobe/items/{item_id}/reanalyze", response_model=ItemOut)
def reanalyze(user: CurrentUser, db: DbSession, item_id: uuid.UUID) -> ItemOut:
    item = wardrobe_service.reanalyze(db, user, wardrobe_service.get_item(db, user, item_id))
    return wardrobe_service.item_out(item)


@router.get("/wardrobe/items/{item_id}/similar", response_model=list[SimilarItem])
def similar(user: CurrentUser, db: DbSession, item_id: uuid.UUID, k: int = Query(6, ge=1, le=20)) -> list[SimilarItem]:
    item = wardrobe_service.get_item(db, user, item_id)
    return [
        SimilarItem(item=wardrobe_service.item_out(i), similarity=s, method=m)  # type: ignore[arg-type]
        for i, s, m in wardrobe_service.similar_items(db, user, item, k)
    ]


@router.get("/jobs/{job_id}", response_model=JobOut)
def job_status(user: CurrentUser, db: DbSession, job_id: uuid.UUID) -> JobOut:
    job = db.scalar(select(Job).where(Job.id == job_id, Job.user_id == user.id))
    if job is None:
        raise NotFoundError("Job not found")
    return JobOut(id=job.id, kind=job.kind, status=job.status, attempts=job.attempts, error=job.error)


@router.get("/media/{image_id}")
def media(user: CurrentUser, db: DbSession, image_id: uuid.UUID) -> Response:
    """Stream an image after verifying ownership. Images are never publicly addressable."""
    image = db.scalar(select(ClothingImage).where(ClothingImage.id == image_id, ClothingImage.user_id == user.id))
    if image is None:
        raise NotFoundError("Image not found")
    try:
        data = get_storage().get(image.storage_key)
    except ValueError as exc:
        raise ValidationAppError("Invalid image reference") from exc
    return Response(
        content=data,
        media_type=image.content_type,
        headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff"},
    )
