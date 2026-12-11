# Çoklu dil ve ayarlar — doğrulama kaydı

**made by stk developer**

Tarih: 2026-12-11

## Uygulanan davranış

- Varsayılan dil İngilizce (`en`). Dil alanı olmayan eski ayarlar ve tanınmayan
  dil değerleri İngilizceyle açılır.
- Altıncı sayfa **Settings / Ayarlar**, mevcut beş sayfanın indekslerini korur.
- Desteklenen diller: English, Türkçe, Deutsch, Español, Français, Português.
- Dil seçimi hemen uygulanır ve kaydedilir. Studio, mini panel, erişilebilirlik
  metinleri, durum/hata iletileri, günlük ve hamle açıklamaları güncellenir.
- Qt'nin standart iletişim kutusu düğmeleri de seçilen dile göre çevrilir.
- Dil geçişi çalışan motoru, konumu, modu, otomatik oynatma tercihini ve
  doğrulanmış devam konumunu korur; işçi protokolü yeniden uygulanmaz.
- Önceki durum paketinden sonra gelen hata mesajı dil değişiminde korunur.
- Temizlenen günlük dil değiştirildiğinde geri gelmez. Günlüklerin Türkçe
  kaynak metinleri tutulur; yeni dil bu kaynaklardan oluşturulur.
- Her çevrilmiş dilde 225 arayüz metni ve 259 durum/günlük şablonu bulunur.
  Türkçe doğrudan kaynak metinleri kullanır.
- FEN, SAN/UCI, motor/profil kimlikleri, dosya yolları ve tam
  `made by stk developer` imzası çevrilmez.

## Test sonuçları

- `python -m unittest chessbot.test_i18n chessbot.test_move_text chessbot.test_move_i18n chessbot.test_mini -q`:
  **42 test geçti**. Dil varsayılanı, ayar geçişi ve kalıcılığı, katalog alanları,
  altı dilde yasal hamle açıklamaları ve mini panel doğrulandı.
- `python -m chessbot.test_ui`: **35 Windows arayüz testi geçti**. Canlı dil
  değişimi, hata koruma, oturum sürekliliği, günlük ve tüm sayfa kontrolleri dahil.
- Son sıra rengi ve başlangıç durumu düzeltmesinden sonra ilgili iki Windows
  arayüz testi yeniden çalıştırıldı ve geçti.
- `python -m unittest chessbot.test_engine_modes chessbot.test_worker chessbot.test_tracking chessbot.test_orientation chessbot.test_auto_flow -q`:
  **134 satranç regresyon testi geçti**.
- `python -m compileall -q chessbot main.py`: başarılı.
- Önceki motor doğrulamasında gerçek Stockfish 19 ile 12 modun tamamı geçti;
  bu yerelleştirme değişikliğinde motor algoritmaları değiştirilmedi.

## Yerleşim ve çıktılar

- Windows üzerinde altı dilin tamamında Studio **610×520** ve mini panel
  **300×200** boyutlarında kontrollerin pencereye sığdığı test edildi.
- Sekiz paylaşılabilir önizleme İngilizce arayüzden üretildi:
  `studio-preview.png`, `studio-animation.gif`, `studio-compact.png`,
  `mini-preview.png`, `studio-calibration.png`, `studio-styles.png`,
  `studio-appearance.png`, `studio-settings.png`.
- Önizlemeler gerçek arayüzün sentetik konumla çalıştırılmasıyla üretildi.
  Yerleşim doğrulaması Qt ölçümleri ve Windows testleriyle yapıldı.
- Kaynak başlıklarında geliştirici imzası korundu; yeni Python kaynakları ve
  çeviri dosyaları da imzayı içerir.
- Gerçek ayar dosyasına yalnızca `language: "en"` eklendi. Dil dışındaki
  tercihlerin standartlaştırılmış JSON SHA-256 değeri korunur:
  `5cd75173dafbf4b32660ac9d599151afb8618c8ead1be6293d948b6c80e426d3`.

Doğrulama pencereleri ayar yazımı ve genel kısayollar yalıtılarak açıldı.
Canlı satranç oturumu veya fareyle hamle oynatma başlatılmadı.
