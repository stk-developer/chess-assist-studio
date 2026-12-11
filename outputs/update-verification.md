# Sıra takibi ve mini panel — doğrulama kaydı

made by stk developer

Tarih: 10 Aralık 2026

## Uygulanan davranış

- Geçersiz görüntü ve eşleşmeyen okumalar son doğrulanmış tahtayı silmez.
- Eksik iki/üç yarım hamle yasal aramayla eşleştirilir; farklı sıra veya hamle
  izinleri veren sonuçlar otomatik kabul edilmez. Tamamlanmayan arama tekrar
  denenebilir.
- Uzun kesintide yeni dizilimden gözlenen yasal hamleyle sıra yeniden kurulur.
- Oyun ortasında bilinmeyen sıra için yasal adaylar tutulur; bilinmeyen geçmiş
  rok/en passant hakları varsayılmaz. Gözlenen özel hamle ayrıca tanınabilir.
- Kaynak/hedef kareleri düşük güven toleransıyla değiştirilemez.
- Yakalama hatası ve tekrarlayan hamle ön kontrolü hatası görüntü bekler.
- Hamle ön kontrolü sırasında gelen durdurma veya sıra komutu eylemi iptal eder.
- Mini panel 340×260 mantıksal piksel açılır; en az 300×200 boyutuna küçülür.
  Öneri, skor, sıra, güven, önde kalma ve başlat/durdur aynı oturumu kullanır.
- F8 hazırlamayı da iptal eder. Durdurma sırasında eski hamle sinyalleri
  gösterilmez; motor hatası temizleme sonrasında okunabilir kalır.

## Tamamlanan kontroller

| Komut | Sonuç |
|---|---|
| `python -m unittest chessbot.test_tracking chessbot.test_worker chessbot.test_mini -q` | 79 test başarılı: 40 takip, 31 worker, 8 mini |
| `python -m chessbot.test_ui` | 18 gerçek Windows/Qt testi başarılı |
| `python -m chessbot.selftest` | Görüntü tanıma, kalibrasyon, siyah perspektif, özel hamleler ve Stockfish 19 stilleri başarılı |
| `python -m compileall -q chessbot main.py` | Başarılı |

Toplam: 97 birim/arayüz testi ve ayrıca sentetik uçtan uca Stockfish testi.
Bu testler gerçek bir site üzerinde fare hamlesi yapmaz.

`mini-preview.png`, uygulamanın örnek konumuyla üretilmiştir. PNG dosyası
ayrıştırılarak doğrulanmıştır; Windows %125 ölçeğinde 425×325 fiziksel piksel,
340×260 mantıksal piksele karşılık gelir. Görsel içerik bu oturumda gözle
incelenemedi; yerleşim boyutları ve kontroller Qt testleriyle denetlendi.

## Sınırlar

- Canlı chess.com/3D Neo ekran okuması, gerçek fare hamleleri ve sitenin terfi
  menüsü bu oturumda doğrulanmadı.
- Ardışık sakin görüntüler arasında doğrudan tek hamle eşleşmesine öncelik
  verilir. Görünmeyen bütün hamle geçmişleri sabit taş görüntüsünden ayrılamaz.
- Oyun ortasında belirsiz sıra, gözlenen sonraki yasal hamleyi bekleyebilir.
- Geçmiş bilinmeden yeniden kurulan durum tam beraberlik geçmişini içermez.

## Doğrulanan kaynakların SHA-256 değerleri

```text
dab6079bfc537e16a8197b2c631483a4734af2c302f7d03494460a5e18d662af  chessbot/tracking.py
b84e966e0ff545745d2633a7c729301696b9be5d9f142600587ef83d130aee19  chessbot/bot.py
1414b16dacdb11168e43a940a0613d4b612388bf4fb45e375516f911dea15ef2  chessbot/gui.py
1878a2435710307ceca8e5de96b26afa8c19d5807d15ba128e8dfd90cc02ceef  chessbot/mini.py
```
