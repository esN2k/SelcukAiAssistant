"""
DOSYA ADI: api/endpoints/admin.py
AMAÇ: Önbellek ve kullanım istatistiklerini yöneticiye sunmak.
NE YAPAR:
  - GET /cache/stats, /analytics/popular, /analytics/hourly, /analytics/models
  - Uçları ADMIN_TOKEN ile korur. Token tanımlı değilse uçlar kapalıdır.
BAĞIMLILIKLAR:
  - fastapi
  - analytics_service, cache_service, config
NOT: İlk sürüm depoya hiç eklenmemişti. Bu dosya 23.12.2026'da, onu kullanan
koda ve docs/API_DOKUMANTASYONU.md dosyasına bakılarak yeniden yazıldı.
"""
from __future__ import annotations

import secrets
from typing import Annotated, Any, Optional

from fastapi import APIRouter, Depends, Header, Query

from analytics_service import analytics_service
from api import error_messages as mesajlar
from cache_service import cache_service
from config import Config
from exceptions import ErisimEngellendiHatasi, YetkiHatasi


def admin_dogrula(x_admin_token: Annotated[Optional[str], Header()] = None) -> None:
    """Giriş: X-Admin-Token başlığı.

    Çıkış: yok.
    İşleyiş: Token tanımlı değilse 403, başlık yanlışsa 401 üretir.
    """
    if not Config.ADMIN_TOKEN:
        raise ErisimEngellendiHatasi(detay=mesajlar.YONETIM_KAPALI)
    if not x_admin_token or not secrets.compare_digest(
        x_admin_token.encode("utf-8"), Config.ADMIN_TOKEN.encode("utf-8")
    ):
        raise YetkiHatasi(detay=mesajlar.YONETIM_ANAHTARI_HATALI)


router = APIRouter(dependencies=[Depends(admin_dogrula)])


def _analitik_yaniti(satirlar: Optional[list[dict[str, Any]]]) -> dict[str, Any]:
    """Giriş: Sorgu sonucu ya da None.

    Çıkış: Yanıt gövdesi.
    İşleyiş: Veritabanı kapalıyken boş listeyi "kayıt yok" gibi göstermez.
    """
    return {
        "enabled": analytics_service.enabled,
        "available": satirlar is not None,
        "items": satirlar or [],
    }


@router.get("/cache/stats")
def cache_stats() -> dict[str, Any]:
    """Çıkış: Önbellek istatistikleri."""
    return cache_service.get_stats()


@router.get("/analytics/popular")
async def popular_questions(
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> dict[str, Any]:
    """Çıkış: En çok sorulan sorular."""
    return _analitik_yaniti(
        await analytics_service.get_popular_questions(limit=limit, days=days)
    )


@router.get("/analytics/hourly")
async def hourly_stats(
    hours: Annotated[int, Query(ge=1, le=720)] = 24,
) -> dict[str, Any]:
    """Çıkış: Saatlik kullanım."""
    return _analitik_yaniti(await analytics_service.get_hourly_stats(hours=hours))


@router.get("/analytics/models")
async def model_stats(
    days: Annotated[int, Query(ge=1, le=365)] = 30,
) -> dict[str, Any]:
    """Çıkış: Model kullanımı."""
    return _analitik_yaniti(await analytics_service.get_model_stats(days=days))
