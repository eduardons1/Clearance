"""Read one passage the caller may see, with its neighbours."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from app.api.deps import CurrentUser, pool_of
from app.identity import principals
from app.persistence.passages import get_readable
from app.schemas import PassageDetail

router = APIRouter()


@router.get("/api/passages/{passage_id}")
def get_passage(request: Request, user: CurrentUser, passage_id: UUID) -> PassageDetail:
    row = get_readable(pool_of(request), passage_id, principals(user))
    if row is None:  # missing and not readable look the same
        raise HTTPException(404, "Passage not found.")
    keys = PassageDetail.model_fields
    return PassageDetail(**dict(zip(keys, row, strict=True)))
