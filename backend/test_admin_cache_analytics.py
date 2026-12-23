"""Önbellek, analitik ve yönetim uçları için birim testleri.

Giriş: Sahte Redis ve PostgreSQL nesneleri.
Çıkış: Servislerin normal ve erişilemez durumdaki davranışı.
İşleyiş: Dış servis çalışmadan sözleşmeyi doğrular.
"""
from typing import Any, Optional
from unittest.mock import AsyncMock, patch

import pytest
import redis
from fastapi.testclient import TestClient

import analytics_service as analitik_modulu
from analytics_service import AnalyticsService
from cache_service import CacheService
from config import Config
from main import app
from providers.base import ChatResult
from providers.ollama_provider import OllamaProvider

client = TestClient(app)


class SahteRedis:
    """Bellekte çalışan, istenince hata veren Redis yerine geçer."""

    def __init__(self) -> None:
        self.veri: dict[str, str] = {}
        self.bozuk = False
        self.cagri = 0

    def _kontrol(self) -> None:
        self.cagri += 1
        if self.bozuk:
            raise redis.ConnectionError("kapalı")

    def get(self, key: str) -> Optional[str]:
        self._kontrol()
        return self.veri.get(key)

    def set(self, key: str, value: str, ex: int) -> None:
        self._kontrol()
        self.veri[key] = value

    def scan_iter(self, match: str, count: int) -> Any:
        self._kontrol()
        return iter([k for k in self.veri if k.startswith(match.rstrip("*"))])


@pytest.fixture
def onbellek() -> tuple[CacheService, SahteRedis]:
    sahte = SahteRedis()
    return CacheService("redis://kullanilmaz", 60, client=sahte), sahte


def test_onbellek_ayni_soruyu_bulur(onbellek):
    servis, _ = onbellek
    servis.set_cached_response("Rektör  kim?", None, True, {"answer": "ğüş"})
    assert servis.get_cached_response("Rektör kim?", None, True) == {"answer": "ğüş"}
    assert servis.get_stats()["entries"] == 1
    assert servis.get_stats()["hit_rate"] == 1.0


def test_onbellek_farkli_ayarlari_ayirir(onbellek):
    servis, _ = onbellek
    servis.set_cached_response("soru", None, True, {"answer": "a"}, {"language": "tr"})
    assert servis.get_cached_response("soru", None, False, {"language": "tr"}) is None
    assert servis.get_cached_response("soru", "x", True, {"language": "tr"}) is None
    assert servis.get_cached_response("soru", None, True, {"language": "en"}) is None


def test_onbellek_redis_kapaliyken_beklemez(onbellek):
    servis, sahte = onbellek
    sahte.bozuk = True
    assert servis.get_cached_response("soru", None, True) is None
    servis.set_cached_response("soru", None, True, {"answer": "a"})
    assert servis.get_stats()["available"] is False
    assert sahte.cagri == 1


def test_onbellek_bozuk_kaydi_yok_sayar(onbellek):
    servis, sahte = onbellek
    servis.set_cached_response("soru", None, True, {"answer": "a"})
    sahte.veri = {k: "{bozuk" for k in sahte.veri}
    assert servis.get_cached_response("soru", None, True) is None


KAYIT: dict[str, Any] = {
    "request_id": "1",
    "question": "soru",
    "answer": "yanıt",
    "model": "m",
    "provider": "ollama",
    "latency_ms": 1.0,
    "rag_enabled": True,
    "success": True,
}


@pytest.mark.asyncio
async def test_analitik_dsn_yoksa_sessiz():
    servis = AnalyticsService(None)
    await servis.log_request(**KAYIT)
    assert servis.enabled is False
    assert await servis.get_model_stats() is None


@pytest.mark.asyncio
async def test_analitik_veritabani_kapaliyken_sohbeti_bozmaz(caplog):
    servis = AnalyticsService("postgresql://kullanici:gizli@localhost/x")
    with patch.object(
        analitik_modulu.asyncpg,
        "create_pool",
        AsyncMock(side_effect=OSError("gizli adres")),
    ) as havuz:
        await servis.log_request(**KAYIT)
        await servis.log_request(**KAYIT)
    assert havuz.await_count == 1
    assert "gizli" not in caplog.text


ADMIN_UCLARI = [
    "/admin/cache/stats",
    "/admin/analytics/popular",
    "/admin/analytics/hourly",
    "/admin/analytics/models",
]


@pytest.mark.parametrize("uc", ADMIN_UCLARI)
def test_admin_token_ister(uc):
    with patch.object(Config, "ADMIN_TOKEN", None):
        assert client.get(uc).status_code == 403
    with patch.object(Config, "ADMIN_TOKEN", "dogru"):
        assert client.get(uc).status_code == 401
        assert client.get(uc, headers={"X-Admin-Token": "yanlis"}).status_code == 401
        assert client.get(uc, headers={"X-Admin-Token": "dogru"}).status_code == 200


@patch("main.appwrite_client", None)
@patch.object(OllamaProvider, "generate", new_callable=AsyncMock)
def test_sohbet_onceki_mesajlara_gore_onbellekler(mock_generate, onbellek):
    servis, _ = onbellek
    mock_generate.side_effect = [
        ChatResult(text="birinci", usage=None),
        ChatResult(text="ikinci", usage=None),
    ]
    soru = {"role": "user", "content": "Bunu biraz daha anlat"}
    gecmis = [
        {"role": "user", "content": "Python nedir?"},
        {"role": "assistant", "content": "Bir programlama dili."},
    ]
    with patch("main.cache_service", servis):
        ilk = client.post("/chat", json={"messages": [soru], "rag_enabled": False})
        tekrar = client.post("/chat", json={"messages": [soru], "rag_enabled": False})
        baska = client.post(
            "/chat", json={"messages": [*gecmis, soru], "rag_enabled": False}
        )
    assert ilk.json()["answer"] == tekrar.json()["answer"] == "birinci"
    assert ilk.json()["request_id"] != tekrar.json()["request_id"]
    assert baska.json()["answer"] == "ikinci"
