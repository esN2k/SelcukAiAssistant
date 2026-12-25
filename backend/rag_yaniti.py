"""Belgeye dayalı yanıtın hazırlanması ve denetlenmesi.

Modele giden mesajları kurar, dönen yanıttaki sayı ve adreslerin belgelerde
gerçekten geçip geçmediğine bakar. Geçmiyorsa yanıt yerine belgenin ilgili
bölümü gösterilir.
"""
from __future__ import annotations

import re
from pathlib import PureWindowsPath
from typing import Any, Sequence

from indeks_temizligi import parca_metni, turkce_kucult
from prompts import build_rag_user_message, rag_no_source_message, rag_system_prompt
from schemas import ChatMessage

_LISTE_NUMARASI = re.compile(r"^\s*(?:\*\*)?\d{1,2}[.)]\s", re.MULTILINE)
_SAYI = re.compile(r"\d+(?:[.,]\d{3})*")
_ADRES = re.compile(r"https?://\S+|www\.\S+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_ADRES_SONU = ".,;:!?)]}>*\"'/"
_KAYNAK_YOK = re.compile(
    r"^\W*(bu bilgi (verilen )?(kaynaklarda|belgelerde) (yok|bulunm|yer alm)"
    r"|this information is not in the (sources|documents))",
)


def kaynak_adi(metadata: dict[str, Any]) -> str:
    """Kaynak dosyanın adı; indeksteki Windows yolları her sistemde çözülür."""
    return PureWindowsPath(str(metadata.get("source", ""))).name


def rag_mesajlari(
    messages: Sequence[ChatMessage],
    parcalar: Sequence[str],
    language: str,
    strict: bool,
) -> list[ChatMessage]:
    """Belgeleri son sorunun yanına koyarak modele gidecek mesajları kurar.

    Genel sistem istemi uzun bir bilgi listesi taşır; küçük modelde belgeyle
    karışmaması için belgeye dayalı yanıtta yerine kısa kurallar verilir.
    """
    sohbet = [m for m in messages if m.role != "system"]
    son = max(i for i, m in enumerate(sohbet) if m.role == "user")
    soru = sohbet[son].content
    yeni = [ChatMessage(role="system", content=rag_system_prompt(language, strict))]
    yeni += sohbet[:son]
    yeni.append(
        # Belgeler eklenince kullanıcı mesajı için konan uzunluk sınırı aşılabilir.
        ChatMessage.model_construct(
            role="user", content=build_rag_user_message(soru, parcalar, language)
        )
    )
    return yeni


def _sayilar(metin: str) -> set[str]:
    """İki ve daha çok basamaklı sayılar; binlik ayırıcılar atılır."""
    bulunan = set()
    for eslesme in _SAYI.findall(metin):
        bulunan.add(re.sub(r"[.,]", "", eslesme))
        bulunan.update(re.split(r"[.,]", eslesme))
    return {s for s in bulunan if len(s) > 1}


def belgede_olmayanlar(yanit: str, parcalar: Sequence[str], soru: str) -> list[str]:
    """Yanıtta geçen ama belgede ve soruda geçmeyen sayı ve adresler."""
    dayanak = turkce_kucult("\n".join([*parcalar, soru]))
    dayanak_en = "\n".join([*parcalar, soru]).lower()
    eksik = []
    for adres in _ADRES.findall(yanit):
        yalin = re.sub(r"^https?://", "", adres).rstrip(_ADRES_SONU)
        if turkce_kucult(yalin) not in dayanak and yalin.lower() not in dayanak_en:
            eksik.append(yalin)
    metin = _LISTE_NUMARASI.sub("", _ADRES.sub(" ", yanit))
    izinli = _sayilar(dayanak)
    for eslesme in _SAYI.findall(metin):
        yalin = re.sub(r"[.,]", "", eslesme)
        if len(yalin) > 1 and yalin not in izinli:
            eksik.append(eslesme)
    return eksik


def yaniti_denetle(
    yanit: str, parcalar: Sequence[str], soru: str, language: str
) -> tuple[str, bool]:
    """Yanıtı döndürür ya da belgeye dayanmıyorsa yerine geçecek metni verir.

    İkinci değer, kaynak adlarının yanıtla birlikte gösterilip gösterilmeyeceğidir.
    """
    if _KAYNAK_YOK.search(turkce_kucult(yanit)) or _KAYNAK_YOK.search(yanit.lower()):
        return rag_no_source_message(language), False
    if not belgede_olmayanlar(yanit, parcalar, soru):
        return yanit, True
    bolum = re.sub(r"\s+", " ", parca_metni(parcalar[0])).strip()
    if language.lower().startswith("en"):
        giris = "I could not produce a reliable answer. The closest passage in the documents:"
    else:
        giris = "Güvenilir bir yanıt çıkaramadım. Belgelerde soruya en yakın bölüm:"
    return f"{giris}\n\n> {bolum}", True
