/// DOSYA ADI: translate_screen.dart
/// AMAÇ: Kullanıcıya metin çeviri arayüzü sunmak.
/// NE YAPAR:
///   - Kullanıcıdan metin alır.
///   - Backend çeviri servisine gönderir.
///   - Çeviri sonucunu ve hataları gösterir.
/// BAĞIMLILIKLAR:
///   - backend_config.dart: API adresleri
///   - error_handler.dart: hata mesajı dönüşümü
///   - error_messages.dart: Türkçe hata metinleri
/// SON DEĞİŞİKLİK: 17.01.2026
library;

import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:selcukaiassistant/config/backend_config.dart';
import 'package:selcukaiassistant/core/errors/error_handler.dart';
import 'package:selcukaiassistant/core/errors/error_messages.dart';
import 'package:selcukaiassistant/helper/pref.dart';
import 'package:selcukaiassistant/l10n/l10n.dart';

/// Çeviri ekranını gösteren ana widget.
class TranslateScreen extends StatefulWidget {
  const TranslateScreen({super.key});

  @override
  State<TranslateScreen> createState() => _TranslateScreenState();
}

/// Çeviri ekranının durum yönetimi sınıfı.
class _TranslateScreenState extends State<TranslateScreen> {
  final TextEditingController _sourceController = TextEditingController();
  String _sourceLang = 'tr';
  String _targetLang = 'en';
  String _translation = '';
  String? _errorMessage;
  bool _isLoading = false;
  static const Map<String, String> _languages = {
    'tr': 'Türkçe',
    'en': 'İngilizce',
    'ar': 'Arapça',
    'de': 'Almanca',
    'fr': 'Fransızca',
    'es': 'İspanyolca',
    'it': 'İtalyanca',
    'ru': 'Rusça',
    'zh': 'Çince',
    'ja': 'Japonca',
    'ko': 'Korece',
    'pt': 'Portekizce',
  };

  /// Giriş: yok.
  /// Çıkış: yok.
  /// İşleyiş: Controller kaynağını temizler.
  @override
  void dispose() {
    _sourceController.dispose();
    super.dispose();
  }

  /// Giriş: yok.
  /// Çıkış: yok.
  /// İşleyiş: Metni backend'e gönderip çeviri sonucunu alır.
  Future<void> _translate() async {
    final text = _sourceController.text.trim();
    if (text.isEmpty) {
      setState(() {
        _errorMessage = ErrorMessages.metinBos;
        _translation = '';
      });
      return;
    }

    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    try {
      final locale = Pref.localeCode ?? L10n.fallbackLocale.languageCode;
      final payload = jsonEncode({
        'text': text,
        'source_lang': _sourceLang,
        'target_lang': _targetLang,
      });
      final response = await http
          .post(
            Uri.parse(BackendConfig.translateTextEndpoint),
            headers: {
              'Content-Type': 'application/json; charset=utf-8',
              'Accept-Language': locale,
            },
            body: payload,
          )
          .timeout(
            const Duration(seconds: 180),
            onTimeout: () => http.Response('', 408),
          );

      if (response.statusCode == 200) {
        final data =
            jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>;
        final translated = (data['translated_text'] as String?)?.trim() ?? '';
        setState(() {
          _translation = translated;
          _errorMessage = translated.isEmpty ? ErrorMessages.ceviriBos : null;
        });
        return;
      }

      final message = ErrorHandler.fromResponse(response);
      setState(() {
        _errorMessage =
            message.isEmpty ? ErrorMessages.ceviriBasarisiz : message;
        _translation = '';
      });
    } on Exception catch (e) {
      setState(() {
        _errorMessage = ErrorHandler.fromException(e);
        _translation = '';
      });
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  /// Giriş: yok.
  /// Çıkış: yok.
  /// İşleyiş: Kaynak ve hedef dili yer değiştirir.
  void _swapLanguages() {
    setState(() {
      final temp = _sourceLang;
      _sourceLang = _targetLang;
      _targetLang = temp;
      if (_translation.isNotEmpty) {
        _sourceController.text = _translation;
        _translation = '';
      }
    });
  }

  /// Giriş: yok.
  /// Çıkış: yok.
  /// İşleyiş: Çeviri metnini panoya kopyalar.
  Future<void> _copyTranslation() async {
    if (_translation.trim().isEmpty) return;
    await Clipboard.setData(ClipboardData(text: _translation));
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Çeviri kopyalandı.')),
    );
  }

  /// Giriş: yok.
  /// Çıkış: Dil seçim öğeleri listesi.
  /// İşleyiş: Dil haritasını Dropdown öğelerine dönüştürür.
  List<DropdownMenuItem<String>> _languageItems() {
    return _languages.entries
        .map(
          (entry) =>
              DropdownMenuItem(value: entry.key, child: Text(entry.value)),
        )
        .toList();
  }

  /// Giriş: yok.
  /// Çıkış: true/false.
  /// İşleyiş: Çeviri butonunun aktif olup olmayacağını belirler.
  bool get _canTranslate =>
      !_isLoading && _sourceController.text.trim().isNotEmpty;

  /// Giriş: BuildContext.
  /// Çıkış: Widget ağacı.
  /// İşleyiş: Ekranın UI bileşenlerini oluşturur.
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Çeviri'),
        centerTitle: true,
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Row(
              children: [
                Expanded(
                  child: DropdownButtonFormField<String>(
                    initialValue: _sourceLang,
                    decoration: const InputDecoration(
                      labelText: 'Kaynak Dil',
                      border: OutlineInputBorder(),
                    ),
                    items: _languageItems(),
                    onChanged: (value) {
                      if (value == null) return;
                      setState(() => _sourceLang = value);
                    },
                  ),
                ),
                const SizedBox(width: 12),
                IconButton(
                  tooltip: 'Dilleri değiştir',
                  onPressed: _swapLanguages,
                  icon: const Icon(Icons.swap_horiz),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: DropdownButtonFormField<String>(
                    initialValue: _targetLang,
                    decoration: const InputDecoration(
                      labelText: 'Hedef Dil',
                      border: OutlineInputBorder(),
                    ),
                    items: _languageItems(),
                    onChanged: (value) {
                      if (value == null) return;
                      setState(() => _targetLang = value);
                    },
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _sourceController,
              minLines: 4,
              maxLines: 8,
              onChanged: (_) => setState(() {}),
              decoration: const InputDecoration(
                labelText: 'Metin',
                hintText: 'Çevrilecek metni girin',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 16),
            ElevatedButton.icon(
              onPressed: _canTranslate ? _translate : null,
              icon: _isLoading
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.translate),
              label: Text(_isLoading ? 'Çeviriliyor...' : 'Çevir'),
            ),
            if (_errorMessage != null) ...[
              const SizedBox(height: 12),
              Text(
                _errorMessage!,
                style: TextStyle(
                  color: Theme.of(context).colorScheme.error,
                ),
              ),
            ],
            const SizedBox(height: 16),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        const Text(
                          'Çeviri',
                          style: TextStyle(
                            fontWeight: FontWeight.w600,
                            fontSize: 16,
                          ),
                        ),
                        IconButton(
                          tooltip: 'Kopyala',
                          onPressed:
                              _translation.isEmpty ? null : _copyTranslation,
                          icon: const Icon(Icons.copy),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    SelectableText(
                      _translation.isEmpty
                          ? 'Çeviri burada görünecek.'
                          : _translation,
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
