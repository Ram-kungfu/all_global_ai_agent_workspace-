"""Analytics API endpoints."""
import logging
from typing import Any, Dict, List

from fastapi import APIRouter, Query

from app.services import analytics_service

log = logging.getLogger(__name__)
router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview")
def overview(days: int = Query(default=30, ge=1, le=365)) -> Dict[str, Any]:
    return analytics_service.overview(days)


@router.get("/daily")
def daily(days: int = Query(default=30, ge=1, le=365)) -> List[Dict[str, Any]]:
    return analytics_service.daily_series(days)


@router.get("/agents")
def agents(days: int = Query(default=30, ge=1, le=365)) -> List[Dict[str, Any]]:
    return analytics_service.per_agent_stats(days)


@router.get("/escalations")
def escalations(
    days: int = Query(default=30, ge=1, le=365),
    limit: int = Query(default=8, ge=1, le=20),
) -> List[Dict[str, Any]]:
    return analytics_service.top_escalation_reasons(days, limit)


@router.get("/activity")
def activity(limit: int = Query(default=15, ge=1, le=100)) -> List[Dict[str, Any]]:
    return analytics_service.recent_activity(limit)


@router.get("/all")
def all_analytics(days: int = Query(default=30, ge=1, le=365)) -> Dict[str, Any]:
    """Single-call bundle — used by dashboard UI."""
    return {
        "overview": analytics_service.overview(days),
        "daily": analytics_service.daily_series(days),
        "agents": analytics_service.per_agent_stats(days),
        "escalations": analytics_service.top_escalation_reasons(days),
        "activity": analytics_service.recent_activity(15),
}
