"""GET /scenarios/{id}/summary: preparation progress and best results."""

from fastapi import APIRouter

from app.db import DbSession
from app.models import SummaryPublic
from app.routers.scenarios import get_scenario_or_404, to_public
from app.summaries import with_summaries

router = APIRouter(tags=["summary"])


@router.get("/scenarios/{scenario_id}/summary", response_model=SummaryPublic)
def read_summary(scenario_id: int, db: DbSession) -> SummaryPublic:
    scenario = to_public(db, get_scenario_or_404(db, scenario_id))
    return with_summaries(db, [scenario])[0].summary
