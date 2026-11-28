"""Safe settings and provider status API (never exposes secret values or API keys)."""

from fastapi import APIRouter, Depends

from app.agents.llm_provider import get_llm_service
from app.core.config import get_settings
from app.core.redis_client import get_cache_client
from app.core.security import get_current_user
from app.database.models import User

router = APIRouter(prefix="/api/settings", tags=["Settings"])


@router.get("/status")
def get_provider_status(_current_user: User = Depends(get_current_user)):
    settings = get_settings()
    llm_info = get_llm_service().active_provider_info()
    cache = get_cache_client()
    return {
        "llm": llm_info,
        "voice": {
            "livekit_url": settings.livekit_url,
            "livekit_configured": bool(settings.livekit_api_key and settings.livekit_api_secret),
            "stt_provider": settings.stt_provider,
            "tts_provider": settings.tts_provider,
            "openai_tts_voice": settings.openai_tts_voice,
        },
        "integrations": {
            "email_provider": settings.email_provider,
            "payment_provider": settings.payment_provider,
            "redis_connected": cache.is_redis_connected,
        },
        "policies": {
            "auto_approve_limit_inr": settings.auto_approve_limit_inr,
            "auto_approve_limit_usd": settings.auto_approve_limit_usd,
            "approval_expiry_hours": settings.approval_expiry_hours,
        },
    }
