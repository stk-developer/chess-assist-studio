# Geliştirici imzası — doğrulama kaydı

**made by stk developer**

Tarih: 2026-12-11

## Eklenen imza

- Ortak ad, geliştirici ve imza metni `chessbot/branding.py` içinde tanımlanır.
- Ana pencere başlığı, uygulama görüntü adı ve geliştirici metaverisi güncellendi.
- Beş Studio sayfasının ortak alt bölümüne ve mini panele görünür imza eklendi.
- Hamle oku değerlendirme balonu ve dört köşeli kalibrasyon ekranı imzalandı.
- Kalibrasyon, profil ve motor iletilerinin toplam 10 iletişim kutusu başlığı
  ortak imza metnini kullanır.
- Oturum başlangıç günlükleri, selftest ve canlı okuma konsol aracı imzalandı.
- 29 Python kaynak dosyasının başına aynı imza yorumu eklendi.
- README, AUTHORS, requirements, başlatma ve kurulum dosyaları güncellendi.
- Yedi Studio/mini önizlemesi son arayüzden yeniden üretildi; `.gitignore`
  bu görsellerin ve Markdown belgelerinin paylaşılmasına izin verir.
- Stockfish geliştirici kredisi ayrı tutuldu.

## Tamamlanan kontroller

- `python -m chessbot.test_ui`: **29 test geçti**.
- `python -m chessbot.test_mini`: **11 test geçti**.
- `python -m compileall -q chessbot main.py`: başarılı.
- `python -m chessbot.design_preview`: yedi önizleme başarıyla üretildi.
- Kaynak başlıklarında ve altı dağıtım dosyasında tam, küçük harfli
  `made by stk developer` metni doğrulandı.
- Windows üzerinde Studio **1100×760**, **640×640** ve **610×520** boyutlarında
  kontrol edildi: imza beş sayfanın tamamında görünür ve pencereye sığar.
- Windows üzerinde mini **340×260**, **320×250** ve **300×200** boyutlarında
  kontrol edildi: imza tam yazı yüksekliğiyle sığar, kontrollerle çakışmaz.
- Mini imzasının yüksekliği Windows yazı ölçüsüne göre 14 piksele çıkarıldı;
  dikey kenar boşlukları ayarlanarak minimum **300×200** boyutu korundu.
- İletişim kutusu başlıklarının ortak imzayı kullandığı kaynak ağacından
  doğrulandı.
- Son Windows boyut kontrolü öncesi ve sonrasında gerçek `config.json`
  dosyasının SHA-256 değeri aynı kaldı. Kontrol pencereleri örnek ayarlarla
  açıldı; ayar yazımı ve genel kısayollar yalıtıldı.

Doğrulamada canlı satranç oturumu veya fareyle hamle oynatma başlatılmadı.
