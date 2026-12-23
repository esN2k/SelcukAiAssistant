"""
DOSYA ADI: analytics_service.py
AMAÇ: Sohbet isteklerinin kullanım kaydını PostgreSQL'de tutmak.
NE YAPAR:
  - Her isteğin sorusunu, modelini ve süresini kaydeder.
  - Popüler soruları, saatlik kullanımı ve model kullanımını özetler.
  - POSTGRES_DSN boşsa ya da veritabanı kapalıysa sohbeti durdurmaz.
BAĞIMLILIKLAR:
  - asyncpg
  - config
NOT: İlk sürüm depoya hiç eklenmemişti. Bu dosya 23.12.2026'da, onu kullanan
koda bakılarak yeniden yazıldı. Yanıtın metni değil uzunluğu saklanır.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Optional

import asyncpg

from config import Config

logger = logging.getLogger(__name__)

# Veritabanı erişilemezse her istekte bağlantı beklenmesin diye verilen ara.
YENIDEN_DENEME_SANIYE = 30.0
BAGLANTI_ZAMAN_ASIMI = 2.0

TABLO_SQL = """
CREATE TABLE IF NOT EXISTS chat_requests (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    request_id TEXT NOT NULL,
    question TEXT NOT NULL,
    answer_length INTEGER NOT NULL,
    model TEXT NOT NULL,
    provider TEXT NOT NULL,
    latency_ms DOUBLE PRECISION NOT NULL,
    rag_enabled BOOLEAN NOT NULL,
    success BOOLEAN NOT NULL
);
CREATE INDEX IF NOT EXISTS chat_requests_created_at_idx
    ON chat_requests (created_at);
"""

EKLE_SQL = """
INSERT INTO chat_requests (
    request_id, question, answer_length, model, provider,
    latency_ms, rag_enabled, success
) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
"""

POPULER_SQL = """
SELECT question, count(*) AS count, max(created_at) AS last_asked
FROM chat_requests
WHERE created_at >= now() - make_interval(days => $1)
GROUP BY question
ORDER BY count DESC, last_asked DESC
LIMIT $2
"""

SAATLIK_SQL = """
SELECT date_trunc('hour', created_at) AS hour,
       count(*) AS requests,
       avg(latency_ms) AS avg_latency_ms
FROM chat_requests
WHERE created_at >= now() - make_interval(hours => $1)
GROUP BY hour
ORDER BY hour
"""

MODEL_SQL = """
SELECT provider, model,
       count(*) AS requests,
       avg(latency_ms) AS avg_latency_ms,
       avg(success::int)::float8 AS success_rate
FROM chat_requests
WHERE created_at >= now() - make_interval(days => $1)
GROUP BY provider, model
ORDER BY requests DESC, provider, model
"""

HATALAR = (asyncpg.PostgresError, asyncpg.InterfaceError, OSError, TimeoutError)


class AnalyticsService:
    """Giriş: PostgreSQL bağlantı adresi.

    Çıkış: Kullanım kaydı ve özetleri.
    İşleyiş: Bağlantı havuzunu ilk ihtiyaçta açar, tabloyu yoksa oluşturur.
    """

    def __init__(self, dsn: Optional[str]) -> None:
        self._dsn = dsn
        self._havuz: Optional[Any] = None
        self._kilit = asyncio.Lock()
        self._kapali_kadar = 0.0

    @property
    def enabled(self) -> bool:
        """Çıkış: POSTGRES_DSN tanımlıysa True."""
        return bool(self._dsn)

    async def _havuzu_al(self) -> Optional[Any]:
        if not self._dsn or time.monotonic() < self._kapali_kadar:
            return None
        async with self._kilit:
            if self._havuz is None and time.monotonic() >= self._kapali_kadar:
                havuz: Optional[Any] = None
                try:
                    async with asyncio.timeout(BAGLANTI_ZAMAN_ASIMI):
                        havuz = await asyncpg.create_pool(
                            self._dsn,
                            min_size=1,
                            max_size=5,
                            command_timeout=BAGLANTI_ZAMAN_ASIMI,
                        )
                        await havuz.execute(TABLO_SQL)
                except HATALAR as exc:
                    if havuz is not None:
                        havuz.terminate()
                    self._hata(exc)
                    return None
                self._havuz = havuz
        return self._havuz

    def _hata(self, exc: BaseException) -> None:
        self._kapali_kadar = time.monotonic() + YENIDEN_DENEME_SANIYE
        # Hata metni bağlantı bilgisi taşıyabilir, yalnızca türü yazılır.
        logger.warning("Analitik veritabanı kullanılamıyor: %s", type(exc).__name__)

    async def log_request(
        self,
        *,
        request_id: str,
        question: str,
        answer: str,
        model: str,
        provider: str,
        latency_ms: float,
        rag_enabled: bool,
        success: bool,
    ) -> None:
        """Giriş: İstek bilgileri.

        Çıkış: yok.
        İşleyiş: Kaydı ekler. Hata olursa günlüğe yazar, isteği bozmaz.
        """
        havuz = await self._havuzu_al()
        if havuz is None:
            return
        try:
            async with asyncio.timeout(BAGLANTI_ZAMAN_ASIMI):
                await havuz.execute(
                    EKLE_SQL,
                    request_id,
                    # PostgreSQL metin alanı NUL karakterini kabul etmez.
                    " ".join(question.replace("\x00", "").split()),
                    len(answer),
                    model,
                    provider,
                    latency_ms,
                    rag_enabled,
                    success,
                )
        except HATALAR as exc:
            self._hata(exc)

    async def _sorgula(self, sql: str, *degerler: int) -> Optional[list[dict[str, Any]]]:
        """Giriş: SQL ve parametreleri.

        Çıkış: Satırlar ya da veritabanı kullanılamıyorsa None.
        İşleyiş: Boş sonuç ile bağlantı sorununu birbirinden ayırır.
        """
        havuz = await self._havuzu_al()
        if havuz is None:
            return None
        try:
            async with asyncio.timeout(BAGLANTI_ZAMAN_ASIMI):
                satirlar = await havuz.fetch(sql, *degerler)
        except HATALAR as exc:
            self._hata(exc)
            return None
        return [dict(satir) for satir in satirlar]

    async def get_popular_questions(
        self, limit: int = 10, days: int = 30
    ) -> Optional[list[dict[str, Any]]]:
        """Çıkış: Son günlerde en çok sorulan sorular."""
        return await self._sorgula(POPULER_SQL, days, limit)

    async def get_hourly_stats(self, hours: int = 24) -> Optional[list[dict[str, Any]]]:
        """Çıkış: Saat başına istek sayısı ve ortalama süre."""
        return await self._sorgula(SAATLIK_SQL, hours)

    async def get_model_stats(self, days: int = 30) -> Optional[list[dict[str, Any]]]:
        """Çıkış: Model başına istek sayısı, ortalama süre ve başarı oranı."""
        return await self._sorgula(MODEL_SQL, days)

    async def close(self) -> None:
        """İşleyiş: Bağlantı havuzunu kapatır."""
        if self._havuz is not None:
            await self._havuz.close()
            self._havuz = None


analytics_service = AnalyticsService(Config.POSTGRES_DSN)
