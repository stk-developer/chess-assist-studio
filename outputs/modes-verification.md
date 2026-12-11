# Modlar, Human seviyesi ve Max — doğrulama kaydı

made by stk developer

Bu kayıt yeni mod güncellemesine aittir. Önceki takip/mini panel raporundan
bağımsızdır.

## Uygulanan davranış

- Toplam 12 mod: Default, Agresif, Defansif, Trader, Human, Crazy, Trapper,
  Brilliant, Max, Pozisyonel, Oyun sonu ve Bullet.
- Brilliant, yasal taş değişimi hesabıyla fedalı/taktik adayları değerlendirir;
  en iyi motor skorundan en fazla 35 centipawn uzaklıktaki adayları seçebilir.
  Alternatif seçilirse en iyi hamleyle ek motor aramasında karşılaştırılır;
  doğrulanmayan alternatif yerine en iyi aday korunur. Zorunlu matlar korunur.
- Human: arayüzde 300–3200. Yerel Elo sınırının altında geniş yasal hamle
  havuzu, sığ analiz ve seviyeye göre değişen hata seçimi kullanılır. Yerel
  Elo aralığında motorun gerçek UCI bestmove seçimi korunur.
- Max: UCI_LimitStrength kapalı, Skill Level 20, tüm CPU iş parçacıkları,
  tek varyant, derinlik sınırı yok. Süre 1–60 saniye, varsayılan 8 saniye.
  Seçili Hash korunur; diğer moda dönünce normal iş parçacığı ayarı geri gelir.
- Pozisyonel merkez/gelişim/hareketliliğe, Oyun sonu geçer piyon/şah etkinliğine
  ağırlık verir. Bullet 0,15 saniyelik aramada motorun en iyi hamlesini seçer.
- Uzun analizler DURDUR/F10/kapanış akışında iptal edilir. Durdurma sonrasında
  eski sonuçla otomatik hamle yapılmasını önleyen worker kontrolleri korunur.

## Otomatik kontroller

```powershell
python -m unittest chessbot.test_engine_modes chessbot.test_worker chessbot.test_tracking chessbot.test_move_text chessbot.test_mini -q
# 117 test geçti.

python -m chessbot.test_ui
# 21 native Windows/Qt testi geçti.

python -m chessbot.selftest
# Görüntü/takip/kalibrasyon/siyah perspektif geçti.
# Stockfish 19 ile 12 modun tamamı yasal hamle üretti; toplam 39,5 saniye.

python -m compileall -q chessbot main.py
# Başarılı.
```

Toplam 138 birim/arayüz regresyonu geçti. Yeni motor testleri; stil seçimlerinin
farklılaşmasını, Brilliant kalite sınırını ve tekrar doğrulamasını, bağlı taşların
yasal alma hesabını, iki renk için mat güvenliğini, Human hata dağılımını, Max
arama/CPU ayarlarını, yeniden başlatmayı ve analiz iptal yarışlarını kapsar.

## Gerçek motor denemeleri

- Kurulu motor: Stockfish 19. UCI_Elo aralığı 1320–3190, CPU sayısı 12.
- Human 300, 800 ve 1500 ayarları gerçek motorda yasal hamle üretti;
  300/800 seviyeleri aynı 1320 ayarına sıkıştırılmadı.
- Brilliant, `1.e4 e5 2.Nf3 d6 3.Bc4 Bg4 4.Nc3 g6` sonrasında `Nxe5`
  fedasını seçti; bu denemede motor değerlendirmesi +2,47 idi.
- 60 saniyeye ayarlanmış Max araması, 0,7 saniye sonra iptal istendiğinde
  başlangıçtan yaklaşık 0,8 saniye içinde döndü; hata oluşmadı.

Brilliant her konumda feda veya bir sitenin `!!` etiketini garanti etmez.
300 gibi seviyeler oyunlarla ölçülmüş Elo değildir; kontrollü güç simülasyonudur.
Canlı web oyununda yeni modlarla fare oynatması bu doğrulamanın parçası değildir.
