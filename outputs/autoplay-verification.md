# Otomatik oynatma ve renk algılama doğrulaması

made by stk developer

Tarih: 2026-12-10

## Sonuç

Altta siyah taşlar görünüyorsa siyah, beyaz taşlar görünüyorsa beyaz oynanır.
Yön iki tutarlı görüntüyle doğrulanır. Kalibrasyonun kayıtlı yönü çalışma
yönünü kilitlemez; okuma, önizleme, ekran oku ve fare koordinatları aynı
gerçek yönü kullanır. Tek bir rakip taşı yönü değiştirmez.

Studio ve mini paneldeki **Otomatik oynat** anahtarları eşzamanlıdır ve
oturum yeniden başlatılmadan uygulanır. Kapama, bekleyen fare hareketlerini
keser. Terfi sırasında kapatıp açma açık seçim menüsünü yeniden kontrol eder;
site otomatik vezir yaptıysa ek tıklama yapılmaz.

Panel oynanacak tahtayı kapatıyorsa mini görünüme geçip boş alana taşınır.
Yer yoksa otomatik oynatma kapalı kalır ve nedeni gösterilir. Mini boyutu
340×260, minimum boyutu 300×200 olarak korunur.

Uzun analizden sonra ekran yeniden doğrulanır; eski konuma ait öneri
gösterilmez. Geçici okuma sorununda aynı FEN için analiz yeniden kullanılabilir.
Gönderilmiş hamlenin doğrulanması uzarsa **Hamle bekleniyor** görünür kalır.
Yeniden tıklama yalnızca önceki konum yeniden doğrulandığında bir kez denenir.

## Doğrulamalar

- `python -m unittest chessbot.test_engine_modes chessbot.test_worker chessbot.test_tracking chessbot.test_move_text chessbot.test_orientation chessbot.test_auto_flow chessbot.test_mini -q`
  — **156 test geçti**. Bunların 47'si worker/fare/terfi, 20'si yön algılama,
  ikisi görüntüden otomatik hamleye uçtan uca akış testidir.
- `python -m chessbot.test_ui` — **29 yerel Windows arayüz testi geçti**.
  Anahtarlar, yön, önizleme, eski mesajların reddi, panel yerleşimi,
  DPI, overlay ve kapanış denetlendi.
- Toplam: **185 test geçti**.
- `python -m chessbot.selftest` — görüntü, takip, kalibrasyon ve siyah
  perspektif geçti. Gerçek **Stockfish 19**, 12 modun tamamında yasal hamle üretti.
- `python -m compileall -q chessbot main.py` — geçti.
- Mevcut `neo3d/preview.png` üzerinde beyaz yön algılandı. Aynı kareler,
  taş resimleri dik tutularak siyah görünümüne taşındığında siyah algılandı.
  Her iki durumda çalışma yönü güveni yaklaşık 0,99; başlangıç kalibrasyonu
  algılama güveni 0,98 oldu. Bu kontrol mevcut profili değiştirmedi.

Uçtan uca testler gerçek sınıflandırıcı, homografi ve yasal konum takibini
kullanır; motor ve fare test nesneleriyle temsil edilir. Beyaz görünümde
beyaz hamlesi, siyah görünümde beyazın açılışı beklendikten sonra siyah
hamlesi gönderilir ve sonraki görüntüden doğrulanır. Duraklatılmış az taşlı
oyun iki yarım hamle ilerlediğinde, aynı ve çevrilmiş görünümde geçmiş
korunarak toparlanma ayrıca sınandı.

## Kayıtlı ayarlar ve kullanım

`config.json`: `board_color=auto`, `suggest_only=false`. Profil `neo3d`,
Max, 8 saniye, 9 iş parçacığı, 512 MB Hash ve görünüm tercihleri korundu.
Max çalışırken mevcut davranışına uygun olarak tüm CPU iş parçacıklarını kullanır.

`run.bat` ile açılır. Tahta görünürken **Başlat / F8** ile oturum başlar;
**F10** durdurur. Uygulamayı açmak tek başına otomatik hamle başlatmaz.

Canlı tarayıcı oyununda gerçek tıklama ve siteye özgü terfi menüsü bu
doğrulamada çalıştırılmadı. Tema, tahta boyutu veya ekran konumu değişirse
yeniden kalibrasyon gerekir. İlk açılışta az taşlı veya belirsiz bir
konumdan yön çıkarılamazsa Beyaz/Siyah elle seçilebilir.
