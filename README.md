# Chess Assist Studio — Stockfish 19 tabanlı tahta asistanı

**made by stk developer**

Uygulama geliştirici kredisi: **stk developer**. Stockfish motoru, Stockfish
geliştiricilerinin ayrı projesidir; ayrıntılar için [AUTHORS.md](AUTHORS.md).

## Windows EXE indir

Python kurmadan çalıştırmak için **[GitHub Releases](https://github.com/stk-developer/chess-assist-studio/releases/latest)**
sayfasından `Chess-Assist-Studio-v1.0.0-windows-x64.zip` dosyasını indir.
ZIP'in **tamamını çıkar**, ardından `ChessAssistStudio.exe` dosyasını aç.
Yanındaki `_internal` klasörünü koru; uygulamanın Qt/Python dosyaları oradadır.
Windows 10/11 **64-bit** gerekir. İlk motor indirmesi için internet gerekir;
Stockfish motoru uygulama ZIP'ine dahil değildir.

EXE ayarları ve kalibrasyonları `%LOCALAPPDATA%\ChessAssistStudio` altında
saklanır; uygulama dosyalarını güncellemek bunları silmez. Arayüz İngilizce
açılır; **Settings → Interface language** üzerinden altı dil seçilebilir.
Kaynak kodundan çalıştırma ve derleme yönergeleri aşağıda ve [BUILDING.md](BUILDING.md).

## Lisans ve kredi

**Copyright (C) 2026 stk developer · made by stk developer**

Uygulama kodunu kullanabilir, değiştirebilir, ticari amaçlarla kullanabilir ve
yeniden dağıtabilirsin: lisans **GNU GPL version 3 only (GPL-3.0-only)**.
Dağıtımda lisans/telif bildirimlerini ve **made by stk developer** kredisini
koru; değiştirilmiş sürümlerini GPL koşullarıyla, karşılık gelen kaynak koduyla
birlikte paylaş. Krediyi koruma şartı GPL v3 bölüm 7(b) kapsamında [NOTICE](NOTICE)
dosyasında, lisansın tam metni [LICENSE](LICENSE) dosyasında yer alır.
Bağımlılıkların lisansları kendilerine aittir. Uygulama garanti verilmeden sunulur.

**made by stk developer** imzası pencere başlığında, bütün Studio sayfalarında,
mini panelde, hamle oku balonunda, kalibrasyonda, iletişim kutularında,
konsol araçlarında ve kaynak dosyalarının başında görünür.

## Studio tasarımı

Arayüz; koyu yeşil, fildişi ve altın tonlarıyla düzenlendi. Yan menüden
**Game desk**, **Board profile**, **Playing styles**, **Appearance**, **Log** ve
**Settings** sayfalarına geçilir. Başlat/durdur kontrolleri bütün sayfalarda
altta sabit kalır. Sayfa ve kontrol adları seçilen dile göre değişir.

## Language / Dil ayarları

The default interface language is **English**. Open **Settings → Interface
language** to select **English, Türkçe, Deutsch, Español, Français or Português**.
The selection is saved and applied immediately to Studio, the mini panel,
status messages, dialogs and verified move explanations.

Varsayılan arayüz dili **İngilizce**. **Settings → Interface language** alanından
Türkçe veya diğer desteklenen diller seçilebilir. Seçim kalıcıdır; dil değişimi
motoru ya da açık oyun oturumunu yeniden başlatmaz. Tahta profili, analiz modu,
fare ayarları, F8/F10 kısayolları ve `made by stk developer` imzası korunur.
Kılavuzun devamındaki Türkçe kontrol adları, Türkçe dil seçimine karşılık gelir.

Eski `config.json` dosyaları dil alanı içermiyorsa İngilizceyle açılır.
Dil tercihi `language` alanında `en`, `tr`, `de`, `es`, `fr` veya `pt` olarak
tutulur; tanınmayan değerlerde İngilizce kullanılır.

Çeviri dosyaları `chessbot/locales/` klasöründedir; Türkçe kaynak metinler
doğrudan kullanılır. Çeviri ve ayar testleri:

```bat
python -m unittest chessbot.test_i18n chessbot.test_move_i18n
python -m chessbot.test_ui
```

- Sayfalar kısa bir solma/kayma geçişiyle açılır. Geçiş tamamlanana kadar
  üzeri kapalı kontrollere tıklanmaz.
- Düğmelerin üzerine gelme, basma ve tıklama efektleri; kayan anahtarlar;
  yumuşak tahta/hamle geçişleri ve animasyonlu güven göstergesi vardır.
- Motor analiz yaparken durum rozeti hareket eder. Gizli bileşenlerin
  animasyonları durur; tahta ve ok için sürekli çalışan animasyon yoktur.
- **Görünüm → Arayüz animasyonları** bütün hareketleri kapatır ve seçim kaydedilir.
- Okun renk, kalınlık, görünürlük ve kare vurgusu ayarları canlı örnekte gösterilir.
- **Mini panel** pencereyi yaklaşık **340 × 260** boyutuna indirir. Önerilen hamle,
  skor, sıra, okuma güveni, **Otomatik oynat** ve başlat/durdur görünür kalır.
  **300 × 200** boyutunda da kontroller kullanılabilir. Sağ üstteki ok düğmesi
  önceki Studio boyutuna döndürür; çalışan oturum kesilmez. Normal pencereyi
  daralttığında da yan menü simgelere iner ve sayfalar kaydırılabilir.
- 12 oyun stili hem kartlardan hem seçim kutusundan seçilebilir. Human hedefi
  **300–3200**, Max düşünme süresi **1–60 saniye** arasında ayarlanabilir.
- Hamle kodunun altında seçilen dilde açıklama görünür. Türkçe seçiliyken
  örneğin `Nxf7` için “g5 karesindeki atı f7 karesine oyna. Rakibin piyonunu alırsın.”
  Açıklama tam pencere ve mini panelde aynıdır; kaynak/hedef kareyi, alınan taşı,
  şah/mat durumunu, rok ve terfiyi gerçek konumdan çıkarır.
- **Otomatik oynat** anahtarı oyun masasında ve mini panelde aynı ayarı değiştirir;
  çalışan oturumda hemen uygulanır. Kapalıyken **Sadece öneri · fare kapalı**
  görünür. Başlat düğmesi bu tercihi kendiliğinden açmaz.
- Panel tahtayı kapatıyorsa otomatik oynatmayı açarken mini görünüme geçip
  tahtanın dışında kalan ekran alanına taşınır. Zaten dışarıdaysa yerinde kalır.
  Yer yoksa otomatik oynatma kapalı tutulur ve **Panel tahtayı kapatıyor;
  paneli tahtanın dışına taşı.** mesajı gösterilir; paneli taşıyıp anahtarı yeniden aç.
- **Tahta yönü** varsayılan olarak **Otomatik (alttaki taşlar)** seçilidir:
  altta siyah varsa siyah, beyaz varsa beyaz oynanır. Algılanan yön önizlemeye
  ve ekran okuna birlikte uygulanır. Yön doğrulanana kadar eski konum ve oklar
  gizlenir, gri **Yön aranıyor** durumu gösterilir.
- Yön iki tutarlı okumayla doğrulanır. Tek bir rakip taşının alta gelmesi yönü
  değiştirmez. Az taşlı bir oyun ilk kez açılıyorsa görüntü yönü belirlemeye
  yetmeyebilir; bu durumda **Beyaz / Siyah** seçilebilir. Takip edilmiş oyunda
  durdurup devam ederken kaçırılan yasal hamleler iki görünümde de kontrol edilir.
- Konum ve günlük kopyalandığında kısa bir bildirim gösterilir. Form alanları
  klavye ve ekran okuyucu için adlandırılmıştır.

Animasyonlar PyQt6 ile masaüstünde çalışır; ayrıca web motoru kurulmaz.
Başlatmak için mevcut `run.bat` dosyasını kullan.

Tasarımın örnek konumla üretilmiş önizlemeleri:

- `outputs/studio-preview.png` — ana ekran
- `outputs/studio-animation.gif` — gerçek arayüz geçişlerinin kısa kaydı
- `outputs/studio-compact.png` — dar görünüm
- `outputs/mini-preview.png` — mini panel
- `outputs/studio-calibration.png`, `outputs/studio-styles.png`, `outputs/studio-appearance.png`
- `outputs/studio-settings.png` — dil ve uygulama ayarları

Önizlemeleri yeniden üretmek için isteğe bağlı komutlar (canlı oyun veya fare
otomasyonu çalıştırmaz; örnek konumu kullanır):

```bat
python -m pip install Pillow
python -m chessbot.design_preview
```

## Arayüz ve Windows düzeltmeleri

- Ana pencere varsayılan olarak **her zaman önde** açılır. Üstteki kutu ile
  kapatılabilir; seçim sonraki açılış için kaydedilir.
- **Oyun masası** sayfasında vektör taşlarla konum ve önerilen hamle gösterilir.
  Yanında hamle, değerlendirme, devam yolu ve okuma güveni; tahtanın altında
  FEN kopyalama bulunur.
- Görünüm sayfasından okun rengi, kalınlığı, görünürlüğü ve kaynak/hedef kare
  vurgusu değiştirilebilir; ok kapatılıp açılınca mevcut öneri geri gelir.
- DPI ayarını GUI açılışında Qt yapar. Eski Windows DPI çağrısı kaldırıldığı için
  `SetProcessDpiAwarenessContext() failed: Erişim engellendi` çakışması giderildi.
  Yönetici olarak çalıştırmak gerekmez.
- Windows 10 2004+ üzerinde ekran oku uygulamanın kendi görüntü yakalamasından
  çıkarılır. Böylece ok taş tanımayı bozmaz. Bu özellik kullanılamazsa öneri
  uygulamadaki tahta önizlemesinde gösterilir ve günlükte açıklanır.
- Ekran koordinatları monitörün başlangıç noktası ve ölçeğiyle dönüştürülür.
  Kalibrasyon profili fiziksel masaüstü koordinatlarını saklar; hatalı köşe
  sıralaması ve görüntü dışındaki köşeler reddedilir. Köşe seçici ana monitördedir.
  Kalibrasyonda sağ tık veya Backspace son köşeyi geri alır, Esc iptal eder.
- Kapanış çalışan iş parçacığını zorla sonlandırmaz; motor/yakalama kapanırken
  pencere yanıt vermeye devam eder. Motor denetimi arayüzü bloke etmez.
- Durdurma isteği fare hareketi ve terfi sırasında denetlenir. Hata/durdurma
  durumunda basılmış fare düğmesi bırakılır. Uyumsuz konumdan hamle yapılmaz.

Ek doğrulama komutları (UI testi kısa süreli yerel test pencereleri açar,
fareyi hareket ettirmez):

```bat
python -m chessbot.test_ui
python -m unittest chessbot.test_worker -v
python -m unittest chessbot.test_tracking -v
python -m unittest chessbot.test_orientation -v
python -m unittest chessbot.test_auto_flow -v
python -m chessbot.test_mini
python -m unittest chessbot.test_move_text -v
python -m unittest chessbot.test_engine_modes -v
```

Arayüz testi gerçek Windows açılışını, önde kalma bayrağını, ekran yakalamadan
okun çıkarılmasını, konum/hamle önizlemesini ve iş parçacığı kapanışını kontrol
eder. Test görüntüleri `outputs/gui-preview.png` ve `outputs/overlay-preview.png`
olarak kaydedilir. Canlı site teması ve terfi menüsü ayrıca kalibrasyon gerektirir.

Ekran görüntüsünden tahtayı okuyan, Stockfish ile analiz eden ve (isteğe bağlı)
fareyi senin yerine oynatan Windows aracı. chess.com ve benzeri tarayıcı
tahtaları için tasarlandı; 3D / Neo taş setleri dahil her görsel sette çalışır
çünkü taş şablonları senin ekranından otomatik çıkarılır.

> Uyarı: chess.com vb. sitelerde otomasyon kurallara aykırıdır ve hesap banı
> riski taşır. Risk operatöründür. Öneri modu (fare kapalı) ile sadece ok
> gösterimi kullanmak en güvenli yoldur.

---

## 1. Kurulum

Gereksinim: Python 3.11+ (PATH'te), Windows 10/11.

```bat
setup.bat
```

Bu komut `requirements.txt` içindeki paketleri kurar:
PyQt6, opencv-python, numpy, mss, pyautogui, pynput, python-chess, requests.

Stockfish ayrıca kurulmaz: **Başlat** veya **Motoru denetle / indir** ilk çalıştırmada
official-stockfish GitHub deposundan son resmi Windows sürümünü indirip
`engines/` altına koyar. İnternet yoksa `engines/stockfish.exe` dosyasını elle
bırakabilirsin.

Başlatma:

```bat
run.bat
```

---

## 2. Kalibrasyon (tek seferlik, ~20 saniye)

1. Tahtayı **başlangıç diziliminde** aç (yeni oyun ekranı yeterli).
2. Tahtada **senin tarafın altta** olsun; otomatik ayar alttaki taşların rengini bulur.
3. Tahta tamamen görünsün; üzerinde menü, sohbet balonu, reklam olmasın.
4. Tahta koordinatlarını kapat (köşe karelerini kirletmesin).
5. Tahtayı **ana monitörde** tut.
6. Sitede **tahtayı otomatik çevir** ayarını kapat; yön sabit kalsın.
7. **Tahta profili** sayfasında **Tahta yönü → Otomatik (alttaki taşlar)** seç →
   **Yeni kalibrasyon**. İstersen **Beyaz altta / Siyah altta** ile elle seçebilirsin.
8. Ekran kararınca tahtanın oyun alanının dört dış köşesine sırayla tıkla:
   SOL ÜST → SAĞ ÜST → SAĞ ALT → SOL ALT.

Son tıktan sonra araç ekranı yakalar, 64 kareyi keser, 32 taş + 32 boş kare
şablonunu başlangıç diziliminden **otomatik etiketler**, aynı kareleri yeniden
sınıflandırarak doğrular ve `profiles/<ad>/` altına kaydeder.

- Doğrulama "OK" değilse tahta başlangıç diziliminde değildir, köşeler yanlış
  tıklanmıştır veya taşlar animasyon ortasında yakalanmıştır. Tekrar kalibre et.
- Profil dosyaları: `profiles/<ad>/profile.json`, `pieces/*.png`, `preview.png`.

---

## 3. Kullanım

| Alan | Anlamı |
|---|---|
| Settings → Interface language / Ayarlar → Dil | Varsayılan İngilizce; altı dil arasında anında ve kalıcı geçiş |
| Profil | Kalibre edilmiş tahta profili |
| Tahta yönü / oynadığın taraf | Otomatik: alttaki taşlardan beyaz/siyah bulunur. Beyaz altta / Siyah altta elle yön seçer; aynı tema ve ölçekte yeniden kalibrasyon gerekmez |
| Mod | Oynatma kişiliği (aşağıdaki tablo) |
| Otomatik oynat | Oyun masası ve mini panelde canlı anahtar: açıkken doğrulanan sıranda hamleleri fareyle oynar; kapalıyken Sadece öneri |
| Yalnızca hamle öner | Fare otomasyonu kapalı; sadece ok + skor gösterir |
| Human hedef seviyesi (Elo) | Sadece `human` modunda 300–3200; motorun yerel alt sınırının altı kontrollü hata simülasyonudur, kalibre edilmiş Elo değildir |
| Max düşünme süresi | Sadece `max` modunda hamle başına 1–60 sn, varsayılan 8 sn |
| İş parçacığı | Diğer modların CPU iş parçacığı ayarı; Max tüm CPU iş parçacıklarını otomatik kullanır |
| Hash belleği | Motorun kullanacağı bellek; Max dahil bütün modlarda seçili değer korunur |
| Hamle gecikmesi | Otomatik oynatmada bekleme aralığı (sn) |
| İnsan benzeri fare | Bezier eğrisi, jitter, basış süresi |
| Terfi taşını otomatik seç | Motorun seçtiği terfi taşını menüde bulup tıklar |
| Ekrandaki hamle okunu göster | Tahta üzerinde şeffaf ok + değerlendirme balonu |
| Hata görüntülerini kaydet | `logs/` altına etiketli tahta görüntüsü yazar |
| Otomatik sıra takibi: Bende / Rakipte | İsteğe bağlı elle sıra düzeltmesi |

**BAŞLAT** otomasyonu başlatır, **DURDUR** durdurur.
Global kısayollar: **F8** başlat/durdur, **F10** acil durdur.
Fareyi ekranın sol üst köşesine çekmek de acil durdurur (pyautogui failsafe).

### Modlar

| Mod | Davranış |
|---|---|
| `default` | En iyi hamle, tam güç |
| `aggressive` | Şah baskısı, fedalar, hücum; ~1.2 piyon feda edebilir |
| `defensive` | Sağlam yapı, rok, kral güvenliği |
| `trader` | Taş değişimi ve sadeleştirme zorlar |
| `human` | 300–3200 hedef seviye; yerel Elo sınırı ve kontrollü hata seçimiyle daha düşük seviye simülasyonu |
| `crazy` | Geniş aday havuzu, yüksek varyans, beklenmedik fedalar |
| `trapper` | Savunmasız taş avı, çatal/tuzak kurma |
| `brilliant` · Brilliant | Kalite payı içinde motorun doğruladığı fedalara ve taktik fırsatlara öncelik verir; sitenin `!!` etiketini garanti etmez |
| `max` · Max | UCI tam güç, tüm CPU iş parçacıkları, tek varyant (SinglePV), derinlik sınırı olmadan ayarlanabilir süreyle en iyi hamleyi arar |
| `positional` · Pozisyonel | Taş hareketliliği, merkez kontrolü ve gelişim odaklı aday seçimi |
| `endgame` · Oyun sonu | Geçer piyon, şah etkinliği ve terfi fırsatı odaklı aday seçimi |
| `bullet` · Bullet | Hızlı aramada bulunan en iyi hamleyi doğrudan seçer; stil nedeniyle başka hamleye geçmez |

Stil modları Stockfish'in MultiPV adaylarını motor skoru ve konumsal ölçütlerle
yeniden sıralar. Default, Max ve Bullet aramanın en iyi hamlesini doğrudan seçer;
Bullet daha kısa, Max ise ayarlanabilir süre kullanır. Bütün seçimler yasal
motor hamlelerinden yapılır. Brilliant bir fedanın iyi olduğunu motorla doğrular;
her konumda feda bulmayı veya bir sitenin tescilli değerlendirmesini garanti etmez.

Human ayarındaki sayı hedef seviyedir. Stockfish'in bildirdiği yerel `UCI_Elo`
alt sınırının altında daha düşük oyun seviyesi kontrollü hatalarla simüle edilir;
özellikle 300 gibi değerler ölçülmüş veya kalibre edilmiş Elo iddiası değildir.

Max, `UCI_LimitStrength` kapalı ve destekleniyorsa en yüksek `Skill Level` ile
çalışır; tüm CPU iş parçacıklarını ve tek varyantı kullanır. Arama derinliği
sınırlandırılmaz; **Max modu → Hamle başına düşünme süresi** süre sınırını belirler.
Varsayılan **8 saniye**, aralık **1–60 saniye**dir. Seçtiğin Hash belleği kullanılır;
diğer modlar için kaydettiğin iş parçacığı sayısı korunur. Daha uzun süre daha
derin analiz olanağı verir; sonuç konuma ve donanıma bağlıdır.

---

## 4. Sıra senkronu

Sıra artık yasal hamle geçmişinden otomatik izlenir. Başlangıç dizilimi ve ilk
açılış hamleleri otomatik tanınır. Görüntü geçici bozulduğunda son doğrulanmış
konum tutulur; tahta netleşince devam edilir. Üç bozuk okumadan sonra konumu
sıfırlama kaldırıldı. Uzun süreli görüntü sorunu da çalışan takibi silmez.

- İki veya üç yarım hamle kaçırılırsa araç sınırlı bir yasal hamle aramasıyla
  mevcut görüntüyü eşleştirir. Hamle sırası veya izinleri farklı birden fazla
  sonuç varsa otomatik hamle yapılmaz.
- Daha uzun kesintide eski konum tutulurken yeni görüntüler izlenir. Yeni
  dizilimden bir yasal hamle daha görüldüğünde sıra yeniden kurulur; bu durumda
  kesinti içindeki bütün hamle geçmişi geri kazanılmış sayılmaz.
- Düşük güvenli kare toleransı, hamlenin kaynak/hedef karelerini değiştiremez.
  Bu kareler doğrulanmadan sıra ilerlemez. İlgisiz en fazla iki düşük güvenli
  kare için son yasal konum kullanılabilir.
- Oyun ortasında açıldığında sabit taş dizilimi her zaman sırayı söylemez.
  **Sıra belirleniyor** durumunda ilk görülen yasal hamle beklenir; bundan sonra
  sıra otomatik kurulur. Hemen öneri istiyorsan **Bende / Rakipte** ile bir kez
  belirtebilirsin. Şah tehdidi tek geçerli sırayı bırakıyorsa bu da tanınır.
- Aynı uygulama oturumunda durdurup yeniden başlatırken son doğrulanmış konum,
  aynı profil ve yön seçimi için tekrar ekranla eşleştirilir. Otomatik modda
  kaydedilen gerçek beyaz/siyah yön de denetlenir; tahta çevrilmişse koordinatlar
  güncellenir. Ekran yasal konumla eşleşmeden geçmişten hamle yapılmaz.
  Yön doğrulanmadan önce eski öneri gösterilmez.
- Başlangıçtan takip edilen rok/en passant bilgisi korunur. Geçmişi bilinmeyen
  bir oyun ortası diziliminde eski rok veya en passant hakkı varsayılmaz.
  Sonraki görüntü açıkça rok veya en passant hamlesini gösterirse gerçekleşen
  hamle tanınabilir; diğer geçmiş haklar bundan çıkarılmaz.
  Eksik hamlelerde farklı yasal sıralar aynı konuma çıkarsa elli hamle sayacı
  için mümkün olan düşük değer kullanılır; tam beraberlik geçmişi görüntüden
  yeniden elde edilemez.

Tahta görünmediğinde veya yasal akışla eşleşmediğinde durum **Otomatik
toparlama** olur; eski öneri temizlenir ve otomasyon bekler. Tahta temasını,
ölçeğini veya yerini değiştirdiysen yeniden kalibrasyon gerekir.
Ekran yakalama hatası veya art arda başarısız hamle ön kontrolü takibi
sonlandırmaz; görüntü geri geldiğinde konum yeniden doğrulanır.

Uzun motor analizinden sonra görüntü, öneri gösterilmeden ve hamle yapılmadan
yeniden kontrol edilir. Geçici okuma bozulmalarında aynı konumun analizi tekrar
kullanılır. Gönderilen hamle görüntüden doğrulanamazsa **Hamle bekleniyor**
durumu görünür kalır; tekrar deneme yalnızca ilk konum yeniden doğrulanırsa
yapılır. Terfi sırasında otomatik oynatmayı kapatıp yeniden açınca açık terfi
menüsü yeniden kontrol edilir; site zaten terfi yaptıysa ek tıklama yapılmaz.

Ardışık sakin görüntüler arasındaki tek yasal hamle doğrudan kabul edilir.
Birden çok hamle kaçırılmışsa iki ve üç yarım hamlelik sonuçlar birlikte
değerlendirilir. Sadece taş görüntüsünden bütün olası görünmeyen hamleleri
ayırt etmek veya oyun ortasında her konumun sırasını anında bilmek mümkün değildir.

---

## 5. Sorun giderme

| Belirti | Çözüm |
|---|---|
| "Kalibrasyon doğrulama hatası" | Tahta başlangıç diziliminde değil, köşeler kaymış veya animasyon yakalanmış. Tekrar kalibre et. |
| Sürekli "Desync" | Profil eski tema/ölçekle alınmış. Aynı tahta boyutu ve temayla yeniden kalibre et; tarayıcı zoom'unu değiştirme. |
| "Tahta okunamıyor: piyon 1/8. sırada" | Terfi menüsünü tamamla, tahtayı açık tut. Devam ederse köşeleri/kalibrasyonu kontrol et. |
| Hamle uygulanmıyor | Oyun masası veya mini panelde **Otomatik oynat** açık mı? **Sadece öneri** görünüyorsa anahtarı aç. Tahta önde, yön ve sıra doğrulanmış olmalı. |
| Gri "Yön aranıyor" | Tahtayı ve alttaki taşları görünür tut; animasyonun bitmesini bekle. Gerekirse **Tahta yönü** alanından Beyaz altta / Siyah altta seç. |
| Terfi menüsü bulunamadı | Site menüsü farklı yerleşimdeyse manuel taşa tıkla; araç izlemeye devam eder. |
| Motor indirilemedi | `engines/` klasörüne `stockfish.exe` koy, **Bul / İndir** bas. |
| Çoklu monitör/ölçek bozuk | Tahtayı ana monitöre al; Windows ölçeklemesi %100–%150 arasında tut. |
| Tahta kendi kendine dönüyor | **Tahta yönü → Otomatik** kullan; yön yeniden doğrulanana kadar hamle yapılmaz. Sürekli dönüş varsa sitede otomatik çevirmeyi kapat. |
| Ok görünmüyor | Overlay yalnızca pencereli tarayıcıda üstte kalır; tam ekran/özel modda görünmez. |
| F8/F10 çalışmıyor | Başka uygulama kısayolu kapmış olabilir; GUI butonlarını kullan. |

Tanılama: `python -m chessbot.live_probe <profil>` ekrandan canlı okuma yapıp
8×8 dizilimi ve güven değerlerini terminale basar.

---

## 6. Dosya düzeni

```
chess_assist/
  main.py                 giriş noktası (DPI farkındalığı + Qt)
  run.bat / setup.bat
  requirements.txt
  AUTHORS.md              uygulama ve Stockfish geliştirici kredileri
  LICENSE / NOTICE        GPL v3 ve geliştirici kredisi şartı
  BUILDING.md             Windows EXE derleme ve doğrulama yönergeleri
  requirements-build.txt  kesin sürümleriyle Windows derleme bağımlılıkları
  build_windows.bat       EXE ve lisans/kaynak arşivi oluşturucu
  .gitignore              yerel ayarlar ve üretilen dosyalar için Git kuralları
  config.json             çalışma ayarları (otomatik yazılır)
  chessbot/
    config.py             Settings, modlar, yollar
    i18n.py               dil seçimi ve arayüz çevirileri
    runtime_i18n.py       durum/günlük iletilerinin çevirileri
    locales/              İngilizce, Almanca, İspanyolca, Fransızca, Portekizce
    engine_setup.py       Stockfish bul/indir
    engine.py             UCI sarmalayıcı + oyun modları
    vision.py             kalibrasyon, sınıflandırıcı, profil
    tracking.py           görüntü → yasal chess.Board geçişi
    automation.py         ekran→tahta geometrisi, insan benzeri fare, terfi
    bot.py                çalışma döngüsü (yakala → oku → analiz → oyna)
    gui.py                PyQt6 arayüzü
    studio.py             tam Studio düzeni
    mini.py               küçük durum ve kontrol paneli
    move_text.py          altı dilde doğrulanmış hamle açıklamaları
    gui_widgets.py        köşe seçici, ok overlay, motor indirici, kısayollar
    boardutil.py          FEN/dizilim yardımcıları
    selftest.py           sentetik tahta ile uçtan uca test
  engines/                Stockfish
  profiles/               kalibrasyon profilleri
  logs/                   run.log + debug görüntüleri
```

Kaynak kodundan çalıştırma yukarıdaki proje klasörlerini kullanır. Paketlenmiş
EXE'de `config.json`, `profiles/`, `engines/` ve `logs/`,
`%LOCALAPPDATA%\ChessAssistStudio` altındadır. `CHESS_ASSIST_DATA_DIR` ortam
değişkeni her iki çalıştırma biçiminde ayrı bir veri klasörü seçebilir.

## 7. Kendi kendini test

```bat
python -m chessbot.selftest
```

Sentetik perspektifli tahta render eder, kalibrasyonu çalıştırır, 16 hamlelik
(rok dahil) ve en passant/terfi içeren dizileri ekran görüntüsünden okuyup
takip eder, geometri ve terfi düğmesi aramasını doğrular, Stockfish varsa
kayıtlı modların tamamında yasal hamle üretip üretmediğini kontrol eder.

## 8. GitHub paylaşımı ve geliştirici kredisi

**made by stk developer**

Uygulama kredisi **stk developer** adına aittir. Kullanılan Stockfish motorunun
kredisi Stockfish geliştiricilerine aittir: [resmî proje](https://stockfishchess.org/)
ve [kaynak kodu](https://github.com/official-stockfish/Stockfish).
Diğer bağımlılıkların kendi geliştirici ve lisans bilgileri geçerlidir;
[AUTHORS.md](AUTHORS.md) uygulama ile motorun katkılarını ayrı belirtir.

`.gitignore`; makineye özgü yollar içerebilen `config.json`, yerel kalibrasyon
profilleri (`profiles/`), indirilen motor dosyaları (`engines/`), günlükler
(`logs/`) ve Python önbelleklerini dışarıda tutar. `outputs/` içindeki imzalı
Studio/mini önizlemeleri ve Markdown doğrulama belgeleri paylaşılabilir;
diğer üretilen ekran yakalamaları dışarıda tutulur. Önizlemeler yukarıdaki
komutla yeniden üretilebilir.
Yeni kurulumda ayarlar ve kalibrasyon profilleri yerel olarak oluşturulur;
Stockfish yukarıdaki kurulum akışından edinilir.

---

**made by stk developer** · Uygulama: stk developer · Motor: Stockfish geliştiricileri
