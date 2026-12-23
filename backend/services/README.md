# Services klasörü

Uç noktaların çağırdığı servis sınıfları burada durur.

## `translategemma_service.py`

`TranslateGemmaService`, Ollama üzerinde çalışan `translategemma:4b` modeliyle Türkçe ve İngilizce arasında çeviri yapar. `api/endpoints/translate.py` bu sınıfı kullanır.

Çeviriden önce sözlükteki akademik terimler ("Selçuk Üniversitesi", "Mezuniyet Projesi" gibi) işaretlenir, çeviriden sonra karşılıklarıyla değiştirilir. Kendi sözlüğünüzü `glossary_path` ile verebilirsiniz.

```python
from services.translategemma_service import TranslateGemmaService

servis = TranslateGemmaService()
sonuc = await servis.translate(
    "Selçuk Üniversitesi Konya'da bulunmaktadır",
    source_lang="tr",
    target_lang="en",
)
```

Model kurulu değilse: `ollama pull translategemma:4b`

## Testler

- `test_translate_helpers.py`: dil tanıma ve sözlük. Model gerekmez.
- `tests/test_integration_thesis.py`: gerçek çeviriler. Ollama açıkken `python -m pytest -m canli` ile çalışır.
