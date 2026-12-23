"""
DOSYA ADI: cache_service.py
AMAÇ: Tekrarlanan sorular için sohbet yanıtlarını Redis'te saklamak.
NE YAPAR:
  - Yanıtı soru, model ve RAG ayarlarına göre saklar ve geri okur.
  - Redis yoksa sohbeti durdurmaz, önbelleksiz devam eder.
BAĞIMLILIKLAR:
  - redis
  - config
NOT: İlk sürüm depoya hiç eklenmemişti. Bu dosya 23.12.2026'da, onu kullanan
koda bakılarak yeniden yazıldı.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any, Optional

import redis

from config import Config

logger = logging.getLogger(__name__)

ANAHTAR_ONEKI = "selcuk_ai:chat:"
# Redis erişilemezse her istekte bağlantı beklenmesin diye verilen ara.
YENIDEN_DENEME_SANIYE = 30.0
BAGLANTI_ZAMAN_ASIMI = 0.5


class CacheService:
    """Giriş: Redis adresi ve saklama süresi.

    Çıkış: Önbellek işlemleri.
    İşleyiş: Redis hatalarını yutar, hata sonrası kısa süre Redis'i denemez.
    """

    def __init__(
        self,
        url: str,
        ttl_seconds: int,
        client: Optional[Any] = None,
    ) -> None:
        self._ttl_seconds = ttl_seconds
        self._client: Any = client or redis.Redis.from_url(
            url,
            decode_responses=True,
            socket_connect_timeout=BAGLANTI_ZAMAN_ASIMI,
            socket_timeout=BAGLANTI_ZAMAN_ASIMI,
        )
        self._kapali_kadar = 0.0
        self._isabet = 0
        self._iska = 0

    @staticmethod
    def _anahtar(
        question: str,
        model: Optional[str],
        rag_enabled: bool,
        ayarlar: Optional[dict[str, Any]],
    ) -> str:
        """Giriş: Soru, model ve yanıtı değiştiren ayarlar.

        Çıkış: Redis anahtarı.
        İşleyiş: Fazla boşlukları siler ve alanların özetini alır.
        """
        icerik = json.dumps(
            {
                "soru": " ".join(question.split()),
                "model": model or "",
                "rag": rag_enabled,
                "ayarlar": ayarlar or {},
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        return ANAHTAR_ONEKI + hashlib.sha256(icerik.encode("utf-8")).hexdigest()

    def _kullanilabilir(self) -> bool:
        return time.monotonic() >= self._kapali_kadar

    def _hata(self, exc: Exception) -> None:
        self._kapali_kadar = time.monotonic() + YENIDEN_DENEME_SANIYE
        logger.warning("Redis kullanılamıyor, önbelleksiz devam ediliyor: %s", exc)

    def get_cached_response(
        self,
        question: str,
        model: Optional[str],
        rag_enabled: bool,
        ayarlar: Optional[dict[str, Any]] = None,
    ) -> Optional[dict[str, Any]]:
        """Giriş: Soru, model ve RAG ayarları.

        Çıkış: Saklanan yanıt ya da None.
        İşleyiş: Kayıt yoksa, bozuksa ya da Redis kapalıysa None döner.
        """
        if not self._kullanilabilir():
            return None
        try:
            kayit = self._client.get(
                self._anahtar(question, model, rag_enabled, ayarlar)
            )
        except redis.RedisError as exc:
            self._hata(exc)
            return None

        if kayit is not None:
            try:
                yanit = json.loads(kayit)
            except ValueError:
                yanit = None
            if isinstance(yanit, dict):
                self._isabet += 1
                return yanit
        self._iska += 1
        return None

    def set_cached_response(
        self,
        question: str,
        model: Optional[str],
        rag_enabled: bool,
        response: dict[str, Any],
        ayarlar: Optional[dict[str, Any]] = None,
    ) -> None:
        """Giriş: Soru, model, RAG ayarları ve yanıt.

        Çıkış: yok.
        İşleyiş: Yanıtı CACHE_TTL_SECONDS süresince saklar.
        """
        if not self._kullanilabilir():
            return
        try:
            self._client.set(
                self._anahtar(question, model, rag_enabled, ayarlar),
                json.dumps(response, ensure_ascii=False),
                ex=self._ttl_seconds,
            )
        except redis.RedisError as exc:
            self._hata(exc)

    def get_stats(self) -> dict[str, Any]:
        """Giriş: yok.

        Çıkış: Önbellek istatistikleri.
        İşleyiş: Sayaçlar bu sürecin başlangıcından itibaren tutulur.
        """
        toplam = self._isabet + self._iska
        istatistik: dict[str, Any] = {
            "available": False,
            "entries": None,
            "hits": self._isabet,
            "misses": self._iska,
            "hit_rate": round(self._isabet / toplam, 3) if toplam else None,
            "ttl_seconds": self._ttl_seconds,
        }
        if not self._kullanilabilir():
            return istatistik
        try:
            istatistik["entries"] = sum(
                1 for _ in self._client.scan_iter(match=f"{ANAHTAR_ONEKI}*", count=500)
            )
            istatistik["available"] = True
        except redis.RedisError as exc:
            self._hata(exc)
        return istatistik


cache_service = CacheService(Config.REDIS_URL, Config.CACHE_TTL_SECONDS)
