"""Çeviri uç noktasının yardımcı fonksiyonları için testler."""
import pytest

from api.endpoints.translate import _detect_language
from services.translategemma_service import TranslateGemmaService


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("جامعة سلجوق", "ar"),
        ("Где находится библиотека", "ru"),
        ("Kütüphane nerede", "tr"),
        ("Where is the library", "en"),
    ],
)
def test_detect_language(text: str, expected: str) -> None:
    assert _detect_language(text) == expected


def test_glossary_matches_university_name() -> None:
    service = TranslateGemmaService()
    text, replacements = service._apply_glossary_pre(
        "Selçuk Üniversitesi", "Turkish", "English"
    )
    assert list(replacements.values()) == ["Selcuk University"]
    assert text in replacements
