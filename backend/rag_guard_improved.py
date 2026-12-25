"""
═══════════════════════════════════════════════════════════════════════════════
GELİŞTİRİLMİŞ RAG GUARD SİSTEMİ
═══════════════════════════════════════════════════════════════════════════════

Modül: rag_guard_improved.py
Açıklama: Aranan parçaları sıralar, ilgisizleri eler

Çalışma Mantığı:
    1. Çok dilli sıralayıcı (cross-encoder) soruyu her adayla birlikte okur ve
       puanlar. Puanı ALT_SINIR'ın altında kalan ya da en iyiden AZAMI_FARK
       kadar geride olan aday atılır.
    2. Sıralayıcı yüklenemezse eski dört katman (sözcük çakışması, anlam
       benzerliği, varlık, niyet) ağırlıklı ortalamayla karar verir.

    Eski katmanlar sıralayıcıyla birlikte çalıştırılmaz: doğru parçaların bir
    kısmını niyet sözcüğü tutmadığı için eliyorlardı.

    Sınırlar evaluation/yanit_sorulari.json ile seçildi.

Güvenlik:
    - Hallucination önleme (LLM'in uydurmasını engelleme)
    - Yanlış bilgi filtreleme
    - Kaynak doğrulama

Yazar: SelçukAI Ekibi
═══════════════════════════════════════════════════════════════════════════════
"""
import logging
from typing import List, Dict, Any, Tuple, Set

from indeks_temizligi import parca_metni

logger = logging.getLogger(__name__)

try:
    from sentence_transformers import SentenceTransformer, util, CrossEncoder
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMERS_AVAILABLE = False
    logger.warning("sentence-transformers guard için mevcut değil")


class ImprovedRAGGuard:
    """
    Geliştirilmiş RAG Guard Sınıfı.
    
    Sıralayıcı yoksa kullanılan katmanlar:
        1. Token overlap - Kelime çakışması kontrolü
        2. Semantic similarity - Anlam benzerliği
        3. Entity matching - Varlık eşleştirme
        4. Intent validation - Niyet doğrulama
    
    Attributes:
        similarity_model: Anlam benzerliği modeli
        reranker: Cross-encoder yeniden sıralayıcı
        intent_map: Niyet anahtar kelime haritası
        stopwords: Durdurma kelimeleri seti
    """
    
    # Türkçe dahil 14 dilde eğitilmiş sıralayıcı; öncekisi yalnız İngilizceydi.
    SIRALAYICI = 'cross-encoder/mmarco-mMiniLMv2-L12-H384-v1'
    ALT_SINIR = -4.0
    AZAMI_FARK = 6.0
    
    def __init__(self):
        self.similarity_model = None
        self.reranker = None
        if SENTENCE_TRANSFORMERS_AVAILABLE:
            try:
                self.reranker = CrossEncoder(self.SIRALAYICI, max_length=512)
                logger.info("✅ RAG Guard sıralayıcıyla başlatıldı")
            except Exception as e:
                logger.warning(f"⚠️ Sıralayıcı yüklenemedi, eski katmanlar kullanılacak: {e}")
                self.similarity_model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')
        else:
            logger.warning("⚠️ RAG Guard semantik modeller olmadan çalışıyor")
        
        # Niyet anahtar kelimeleri
        self.intent_map = {
            "exam": ["sınav", "final", "vize", "ara sınav", "bütünleme", "mazeret", "exam"],
            "registration": ["kayıt", "başvuru", "tescil", "kesin kayıt", "registration"],
            "schedule": ["takvim", "tarih", "program", "ne zaman", "when", "schedule"],
            "location": ["nerede", "adres", "kampüs", "bina", "yer", "where", "location"],
            "requirements": ["gerekli", "şart", "belge", "koşul", "evrak", "requirement"],
            "curriculum": ["müfredat", "ders", "program", "curriculum", "course"],
            "contact": ["iletişim", "telefon", "email", "contact"],
            "deadline": ["son tarih", "deadline", "süre", "kadar"],
            "fees": ["harç", "ücret", "öğrenim ücreti", "fee", "tuition", "ödeme", "payment"]
        }
        
        # Türkçe durdurma kelimeleri
        self.stopwords = {
            'ne', 'zaman', 'nerede', 'nasıl', 'mi', 'mı', 'mü', 'mu',
            'için', 've', 'ile', 'bu', 'şu', 'o', 'bir', 'de', 'da',
            'the', 'is', 'are', 'what', 'when', 'where', 'how'
        }
    
    def validate_and_rerank(self, query: str, contexts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Bağlamları doğrular ve yeniden sıralar.
        
        Args:
            query: Kullanıcı sorgusu
            contexts: Doğrulanacak bağlam listesi
        
        Returns:
            Doğrulanmış ve sıralanmış bağlam listesi
        """
        if not contexts:
            logger.warning("⚠️ Doğrulanacak bağlam yok")
            return []
        
        if self.reranker:
            try:
                return self._rerank_and_filter(query, contexts)
            except Exception as e:
                logger.error(f"❌ Sıralama başarısız, eski katmanlar kullanılıyor: {e}")
        
        validated = []
        
        for ctx in contexts:
            is_relevant, score, details = self._multi_layer_check(query, ctx['content'])
            
            if is_relevant:
                ctx['guard_score'] = score
                ctx['guard_details'] = details
                validated.append(ctx)
            else:
                source = ctx['metadata'].get('source', 'unknown')
                source_short = source[:30] + '...' if len(source) > 30 else source
                logger.warning(f"❌ REDDELDİ: kaynak={source_short}, skor={score:.2f}, sebep={details.get('reason', 'dusuk_skor')}")
        
        if not validated:
            logger.warning(f"⚠️ Tüm {len(contexts)} bağlam reddedildi, sorgu: {query}")
            return []
        
        reranked = sorted(validated, key=lambda x: x['guard_score'], reverse=True)
        
        logger.info(f"🛡️ Guard: {len(contexts)} → {len(reranked)} bağlam (reddedilen: {len(contexts) - len(reranked)})")
        
        return reranked
    
    def _multi_layer_check(self, question: str, context: str) -> Tuple[bool, float, Dict[str, Any]]:
        """
        4-katmanlı doğrulama yapar.
        
        Args:
            question: Kullanıcı sorusu
            context: Kontrol edilecek bağlam
        
        Returns:
            (geçerli_mi, skor, detaylar) tuple'ı
        """
        details: Dict[str, Any] = {}
        
        # Katman 1: Token çakışması
        q_tokens = self._tokenize(question)
        c_tokens = self._tokenize(context)
        
        if not q_tokens:
            return False, 0.0, {'reason': 'empty_query'}
        
        overlap = len(q_tokens & c_tokens) / max(len(q_tokens), 1)
        details['token_overlap'] = overlap
        
        # Katman 2: Anlam benzerliği
        if self.similarity_model:
            q_emb = self.similarity_model.encode(question, convert_to_tensor=True)
            c_emb = self.similarity_model.encode(context[:512], convert_to_tensor=True)
            semantic = util.cos_sim(q_emb, c_emb).item()
        else:
            semantic = overlap  # Token çakışmasına geri dön
        
        details['semantic'] = semantic
        
        # Katman 3: Varlık eşleştirme
        q_entities = self._extract_entities(question)
        c_entities = self._extract_entities(context)
        entity_score = len(q_entities & c_entities) / max(len(q_entities), 1) if q_entities else 0.5
        details['entity'] = entity_score
        
        # Katman 4: Niyet doğrulama
        intent_score, intent_match = self._intent_match(question, context)
        details['intent'] = intent_score
        details['intent_match'] = intent_match
        
        # Ağırlıklı birleştirme
        final_score = (
            overlap * 0.2 +
            semantic * 0.4 +
            entity_score * 0.2 +
            intent_score * 0.2
        )
        
        details['final_score'] = final_score
        
        # Niyete göre uyarlanabilir eşik
        if intent_match and intent_score > 0.7:
            threshold = 0.20  # Güçlü niyet eşleşmesi için düşük eşik
        else:
            threshold = 0.25  # Standart eşik
        
        is_relevant = final_score >= threshold
        
        if not is_relevant:
            details['reason'] = 'below_threshold'
        
        logger.debug(f"🛡️ Scores: token={overlap:.2f}, semantic={semantic:.2f}, "
                    f"entity={entity_score:.2f}, intent={intent_score:.2f}, final={final_score:.2f}")
        
        return is_relevant, final_score, details
    
    def _tokenize(self, text: str) -> Set[str]:
        """Metni tokenize eder ve temizler."""
        tokens = text.lower().split()
        # Durdurma kelimelerini ve kısa token'ları kaldır
        return {t for t in tokens if len(t) >= 3 and t not in self.stopwords}
    
    def _extract_entities(self, text: str) -> Set[str]:
        """Adlandırılmış varlıkları çıkarır (basit yaklaşım)."""
        entities = set()
        text_lower = text.lower()
        
        # Üniversiteye özgü varlıklar
        entity_patterns = [
            'selçuk', 'selcuk', 'üniversite', 'university',
            'bilgisayar', 'mühendislik', 'engineering',
            'teknoloji', 'fakülte', 'faculty',
            'bologna', 'erasmus', 'farabi', 'mevlana',
            'obs', 'akts', 'oidb'
        ]
        
        for pattern in entity_patterns:
            if pattern in text_lower:
                entities.add(pattern)
        
        # Sayıları çıkar (tarihler, yıllar, vb.)
        import re
        numbers = re.findall(r'\d{4}', text)  # Yıllar
        entities.update(numbers)
        
        return entities
    
    def _intent_match(self, question: str, context: str) -> Tuple[float, bool]:
        """
        Niyet doğrulaması yapar - kritik!
        
        Returns:
            (skor, guclu_eslesme_var_mi) tuple'ı
        """
        q_intents = set()
        c_intents = set()
        
        question_lower = question.lower()
        context_lower = context.lower()
        
        for intent, keywords in self.intent_map.items():
            if any(kw in question_lower for kw in keywords):
                q_intents.add(intent)
            if any(kw in context_lower for kw in keywords):
                c_intents.add(intent)
        
        if not q_intents:
            # Belirli niyet tespit edilemedi, nötr skor
            return 0.5, False
        
        # Çakışmayı hesapla
        overlap = len(q_intents & c_intents)
        
        # Çelişen niyetleri kontrol et
        # Örnek: Soru "sınav" hakkında ama bağlam "kayıt" hakkında
        conflicting = c_intents - q_intents
        
        if conflicting and len(conflicting) > len(q_intents):
            # Çelişen niyetler için güçlü ceza
            return 0.1, False
        
        if overlap == 0:
            # Niyet eşleşmesi yok
            return 0.2, False
        
        # Skoru hesapla
        score = overlap / len(q_intents)
        has_strong_match = score >= 0.7
        
        return score, has_strong_match
    
    def _rerank_and_filter(self, query: str, contexts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Adayları sıralayıcıyla puanlar, ilgisizleri eler.
        
        Args:
            query: Kullanıcı sorgusu
            contexts: Sıralanacak bağlamlar
        
        Returns:
            Puanı yeterli bağlamlar, iyiden kötüye
        """
        scores = self.reranker.predict([(query, parca_metni(ctx['content'])) for ctx in contexts])
        for ctx, score in zip(contexts, scores):
            ctx['rerank_score'] = float(score)
        
        reranked = sorted(contexts, key=lambda x: x['rerank_score'], reverse=True)
        sinir = max(self.ALT_SINIR, reranked[0]['rerank_score'] - self.AZAMI_FARK)
        kept = [ctx for ctx in reranked if ctx['rerank_score'] >= sinir]
        logger.info(
            f"🛡️ Guard: {len(contexts)} adaydan {len(kept)} kaldı, "
            f"en iyi puan {reranked[0]['rerank_score']:.1f}"
        )
        return kept
    
    def filter_by_intent(self, query: str, contexts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Ek niyet tabanlı filtreleme yapar.
        
        Args:
            query: Kullanıcı sorgusu
            contexts: Filtrelenecek bağlamlar
        
        Returns:
            Filtrelenmiş bağlam listesi
        """
        q_intents = set()
        question_lower = query.lower()
        
        for intent, keywords in self.intent_map.items():
            if any(kw in question_lower for kw in keywords):
                q_intents.add(intent)
        
        if not q_intents:
            return contexts
        
        filtered = []
        for ctx in contexts:
            c_intents = set()
            context_lower = ctx['content'].lower()
            
            for intent, keywords in self.intent_map.items():
                if any(kw in context_lower for kw in keywords):
                    c_intents.add(intent)
            
            # Niyet çakışması varsa koru
            if q_intents & c_intents:
                filtered.append(ctx)
        
        return filtered if filtered else contexts


# Tekil örnek (Singleton)
_rag_guard_improved = None

def get_improved_rag_guard() -> ImprovedRAGGuard:
    """Geliştirilmiş RAG Guard tekil örneğini alır veya oluşturur."""
    global _rag_guard_improved
    
    if _rag_guard_improved is None:
        _rag_guard_improved = ImprovedRAGGuard()
    
    return _rag_guard_improved
