"""Selçuk AI Asistanı için asenkron Ollama servis istemcisi."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, AsyncIterator, Optional

import httpx
from fastapi import HTTPException

from api import error_messages as mesajlar
from config import Config

logger = logging.getLogger(__name__)


class OllamaService:
    """Giriş: Yapılandırma değerleri.

    Çıkış: Metin/usage üreten servis çağrıları.
    İşleyiş: Ollama HTTP uç noktalarıyla konuşur.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: Optional[int] = None,
        max_retries: int = 3,
        retry_delay: float = 1.0,
    ) -> None:
        """Giriş: URL, timeout ve retry ayarları.

        Çıkış: Nesne.
        İşleyiş: İstemciyi yapılandırır.
        """
        self.base_url = base_url or Config.OLLAMA_BASE_URL
        self.timeout = timeout or Config.OLLAMA_TIMEOUT
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.api_url = f"{self.base_url}/api/chat"

        logger.info(
            "Ollama servisi başlatıldı: url=%s timeout=%ss max_retries=%s",
            self.api_url,
            self.timeout,
            self.max_retries,
        )

    @staticmethod
    def _validate_messages(messages: list[dict[str, str]]) -> None:
        """Giriş: Mesaj listesi.

        Çıkış: Hata veya None.
        İşleyiş: Boş listeyi engeller.
        """
        if not messages:
            raise HTTPException(
                status_code=400, detail=mesajlar.MESAJ_LISTESI_BOS
            )

    @staticmethod
    def _secenekler(temperature: float, top_p: float, max_tokens: int) -> dict[str, Any]:
        """Giriş: Üretim parametreleri.

        Çıkış: Ollama `options` sözlüğü.
        İşleyiş: Bağlam boyu açıkça verilir; verilmezse Ollama kendi
        varsayılanını kullanır ve uzun istemin başını atabilir.
        """
        return {
            "temperature": temperature,
            "top_p": top_p,
            "top_k": 40,
            "repeat_penalty": Config.OLLAMA_REPEAT_PENALTY,
            "num_predict": max_tokens,
            "num_ctx": Config.MAX_CONTEXT_TOKENS,
        }

    @staticmethod
    def _clean_reasoning_artifacts(text: str) -> str:
        """Giriş: Ham metin.

        Çıkış: Temiz metin.
        İşleyiş: Düşünce izlerini ayıklar.
        """
        import re

        if not text or not text.strip():
            return "Merhaba! Ben Selçuk AI Asistanı. Size nasıl yardımcı olabilirim?"

        original_text = text

        text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
        text = text.replace("<|im_end|>", "").replace("<|im_start|>", "")
        text = text.replace("<|end|>", "").replace("<|start|>", "")

        reasoning_patterns = [
            r"^[^.!?\n]*\b(okay|alright|let me|let me think|hmm|wait)\b[^.!?\n]*[\n.]",
            r"^[^.!?\n]*\b(tamam|peki|düşünelim|dusunelim|"
            r"bakalım|bakalim|bir dakika)\b[^.!?\n]*[\n.]",
        ]
        for pattern in reasoning_patterns:
            text = re.sub(pattern, "", text, flags=re.IGNORECASE | re.MULTILINE)

        merhaba_matches = list(re.finditer(r"\bMerhaba[!.,]?", text, re.IGNORECASE))
        if merhaba_matches:
            text = text[merhaba_matches[-1].start() :]
        elif re.search(r"^##\s", text, re.MULTILINE):
            header_match = re.search(r"^##\s", text, re.MULTILINE)
            if header_match:
                text = text[header_match.start() :]

        text = re.sub(r"\n{3,}", "\n\n", text).strip()

        if not text:
            if "<think>" not in original_text.lower():
                return original_text.strip()
            return "Merhaba! Ben Selçuk AI Asistanı. Size nasıl yardımcı olabilirim?"

        return text

    async def generate(
        self,
        messages: list[dict[str, str]],
        model: str,
        temperature: float,
        top_p: float,
        max_tokens: int,
    ) -> dict[str, Any]:
        """Giriş: Mesajlar ve üretim parametreleri.

        Çıkış: Metin/usage sözlüğü.
        İşleyiş: `/api/chat` çağrısı yapar.
        """
        self._validate_messages(messages)
        model = model or Config.OLLAMA_MODEL

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for attempt in range(self.max_retries):
                try:
                    payload = {
                        "model": model,
                        "messages": messages,
                        "stream": False,
                        # Düşünen modellerde yanıt payı düşünceye gitmesin.
                        "think": False,
                        "options": self._secenekler(temperature, top_p, max_tokens),
                    }

                    response = await client.post(
                        self.api_url,
                        json=payload,
                        headers={"Content-Type": "application/json; charset=utf-8"},
                    )
                    response.encoding = "utf-8"

                    if response.status_code != 200:
                        error_detail = self._parse_error_response(response)
                        raise HTTPException(
                            status_code=response.status_code,
                            detail=f"{mesajlar.OLLAMA_API_HATA}: {error_detail}",
                        )

                    data = response.json()
                    message = data.get("message") or {}
                    answer = message.get("content", "")
                    if not answer:
                        return {
                            "text": mesajlar.OLLAMA_YANIT_YOK,
                            "usage": None,
                        }

                    cleaned = self._clean_reasoning_artifacts(answer)
                    usage = {
                        "prompt_tokens": data.get("prompt_eval_count"),
                        "completion_tokens": data.get("eval_count"),
                    }
                    return {"text": cleaned, "usage": usage}

                except httpx.ReadTimeout:
                    if attempt < self.max_retries - 1:
                        await asyncio.sleep(self.retry_delay * (attempt + 1))
                        continue
                    raise HTTPException(
                        status_code=504,
                        detail=mesajlar.OLLAMA_ZAMAN_ASIMI,
                    )
                except httpx.RequestError as exc:
                    if attempt < self.max_retries - 1:
                        await asyncio.sleep(self.retry_delay * (attempt + 1))
                        continue
                    raise HTTPException(
                        status_code=503,
                        detail=f"{mesajlar.OLLAMA_BAGLANTI}: {exc}",
                    )

        raise HTTPException(status_code=500, detail=mesajlar.OLLAMA_GENEL)

    async def generate_stream(
        self,
        messages: list[dict[str, str]],
        model: str,
        temperature: float,
        top_p: float,
        max_tokens: int,
    ) -> AsyncIterator[dict[str, Any]]:
        """Giriş: Mesajlar ve üretim parametreleri.

        Çıkış: Token akışı.
        İşleyiş: Stream çağrısı yapar.
        """
        self._validate_messages(messages)
        model = model or Config.OLLAMA_MODEL

        payload = {
            "model": model,
            "messages": messages,
            "stream": True,
            # Düşünen modellerde yanıt payı düşünceye gitmesin.
            "think": False,
            "options": self._secenekler(temperature, top_p, max_tokens),
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream(
                    "POST",
                    self.api_url,
                    json=payload,
                    headers={"Content-Type": "application/json; charset=utf-8"},
                ) as response:
                    if response.status_code != 200:
                        raise HTTPException(
                            status_code=response.status_code,
                            detail=(
                                f"{mesajlar.OLLAMA_API_HATA}: "
                                f"HTTP {response.status_code}"
                            ),
                        )

                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        try:
                            data = json.loads(line)
                        except json.JSONDecodeError:
                            continue

                        message = data.get("message") or {}
                        token = message.get("content", "")
                        done = bool(data.get("done", False))
                        usage = None
                        if done:
                            usage = {
                                "prompt_tokens": data.get("prompt_eval_count"),
                                "completion_tokens": data.get("eval_count"),
                            }
                        yield {"token": token, "done": done, "usage": usage}
        except httpx.ReadTimeout as exc:
            raise HTTPException(
                status_code=504,
                detail=mesajlar.OLLAMA_ZAMAN_ASIMI,
            ) from exc
        except httpx.RequestError as exc:
            raise HTTPException(
                status_code=503,
                detail=f"{mesajlar.OLLAMA_BAGLANTI}: {exc}",
            ) from exc

    async def health_check(self, model: Optional[str] = None) -> dict[str, Any]:
        """Giriş: Model adı (opsiyonel).

        Çıkış: Sağlık bilgisi.
        İşleyiş: `/api/tags` ile model listesini kontrol eder.
        """
        model = model or Config.OLLAMA_MODEL
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.base_url}/api/tags")

                if response.status_code == 200:
                    models = response.json().get("models", [])
                    model_names = [m.get("name") for m in models]
                    model_available = self._is_model_available(model, model_names)
                    return {
                        "status": "healthy" if model_available else "degraded",
                        "ollama_url": self.base_url,
                        "model": model,
                        "model_available": model_available,
                        "available_models": model_names,
                    }
                return {
                    "status": "unhealthy",
                    "ollama_url": self.base_url,
                    "model": model,
                    "error": f"HTTP {response.status_code}",
                }
        except httpx.RequestError:
            return {
                "status": "unhealthy",
                "ollama_url": self.base_url,
                "model": model,
                "error": mesajlar.OLLAMA_BAGLANTI_BASARISIZ,
            }

    async def list_model_names(self) -> list[str]:
        """Giriş: yok.

        Çıkış: Model adları listesi.
        İşleyiş: `/api/tags` listesini döndürür.
        """
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                if response.status_code != 200:
                    return []
                models = response.json().get("models", [])
                return [m.get("name") for m in models if m.get("name")]
        except httpx.RequestError:
            return []

    @staticmethod
    def _is_model_available(target_model: str, available_models: list[str]) -> bool:
        """Giriş: Hedef model ve mevcut modeller.

        Çıkış: bool.
        İşleyiş: Model adında temel eşleşme yapar.
        """
        if not target_model or not available_models:
            return False
        if target_model in available_models:
            return True
        target_base = target_model.split(":")[0]
        for model in available_models:
            if target_base == model.split(":")[0]:
                return True
        return False

    @staticmethod
    def _parse_error_response(response: httpx.Response) -> str:
        """Giriş: HTTP yanıtı.

        Çıkış: Hata metni.
        İşleyiş: JSON error alanını okur.
        """
        try:
            error_data = response.json()
            return error_data.get("error", response.text)
        except (ValueError, KeyError, AttributeError):
            return response.text or f"HTTP {response.status_code}"
