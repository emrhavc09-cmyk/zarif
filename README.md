# Zarif — Windows için macOS tarzı görünüm

Windows 11'e macOS havası veren hafif bir araç: görev çubuğunun yerine sürüklenebilir **Deck**
(animasyonlu robot + iki yana açılan uygulama şeridi), kameranın altına gömülü **çentik**,
yumuşak tonlu **Denetim Merkezi**, **MGM hava durumu**, **Uygulamalar** ekranı ve tek yerden
yönetilen, **geri alınabilir** görünüm ayarları.

## Ekran görüntüleri

**Dock temaları** — Füme Cam, Monokrom Minimalist, Soft Minimal

![Füme Cam](docs/dock-fume.png)
![Monokrom Minimalist](docs/dock-mono.png)
![Soft Minimal](docs/dock-pastel.png)

**Ekran kenarında** — Deck sağ ya da sol kenardaysa uygulamalar yukarı ve aşağı yayılır

<img src="docs/dock-vertical.png" width="70%" alt="Kenarda dikey Dock (Füme Cam, Monokrom, Soft Minimal)">

**Robot** — fare uzaktayken mutlu, üstüne gelince sinirli (açık ve koyu)

![Robot](docs/robot.png)

**Üst çentik**

![Çentik](docs/notch.png)

**Denetim Merkezi ve hava durumu**

<p>
  <img src="docs/control-center-light.png" width="32%" alt="Denetim Merkezi (açık)">
  <img src="docs/control-center-dark.png" width="32%" alt="Denetim Merkezi (koyu)">
  <img src="docs/weather.png" width="24%" alt="Hava durumu">
</p>

**Ayarlar → Kişiselleştirme → Dock Görünümü**

![Ayarlar](docs/settings.png)

## Çalıştırma

Gereken paketler PySide6 ve numpy; `winrt-*` paketleri isteğe bağlıdır (Denetim Merkezi'ndeki müzik
kontrolleri ve gerçek Wi‑Fi/Bluetooth anahtarları için):

```powershell
pip install -r requirements.txt
```

```powershell
pythonw main.py
```

Ayar penceresiyle açmak için `pythonw main.py --ayarlar`. Zarif zaten açıksa ikinci çalıştırma
yalnızca ayar penceresini öne getirir; `python main.py --cik` açık olanı kapatır. Sistem
tepsisindeki simgeden Dock'u / çentiği açıp kapatabilir veya uygulamadan çıkabilirsin.

## Neler var

| Bileşen | Özellikler |
|---|---|
| **Deck** | Görev çubuğunun yerine tek, sürüklenebilir bir robot simgesi. Fare uzaktayken mutlu; üstüne gelince sinirlenir, kızarır, buhar çıkarır ve `#@$%!` diye söylenir. Aynı anda sabitli ve açık uygulamalar simgenin iki yanına yayılır; simge ekranın sağ/sol kenarındaysa yukarı-aşağı yayılır. Açık uygulama sayısı rozette görünür. |
| **Dock temaları** | **Ayarlar → Kişiselleştirme → Dock Görünümü**: Füme Cam (yarı şeffaf, bulanık cam), Monokrom Minimalist (antrasit, gri logolar), Soft Minimal (marka rengine göre pastel zeminler). Anında, ~250 ms yumuşak geçişle uygulanır ve kaydedilir; bot animasyonu kesintiye uğramaz, yalnızca gövde renkleri değişir. |
| **Çubuk Dock** (isteğe bağlı) | Fareyle büyüme efekti, açılırken zıplama, açık uygulamaların altında nokta, sabitli olmayan açık uygulamalar ayraçtan sonra, İndirilenler ve Çöp Kutusu, simgeleri aynı yuvarlak karelere oturtma. **Akıllı gizleme:** ekranı kaplayan ya da Dock'a uzanan bir pencere öndeyken çekilir, fare alt kenara gidince belirir — pencereler ekranı boşluksuz kaplar. Dosya/kısayol/klasör sürükleyerek ekle, sağ tıkla kaldır veya pencereler arasında geç. |
| **Çentik** | Ekranın üst ortasında, kameranın altında küçük siyah bir çentik. Fare yaklaşınca siyah bir ovale açılır: Zarif menüsü (güç, ayarlar, görev çubuğu), öndeki uygulamanın pencere menüsü, hava durumu, pil, Wi‑Fi, Denetim Merkezi, saat/tarih. Ekranda yer ayırmaz. |
| **Hava durumu** | Veriler doğrudan Meteoroloji Genel Müdürlüğü'nden (servis.mgm.gov.tr) alınır, 15 dakikada bir yenilenir. Şehirleri **Ayarlar → Hava Durumu**'ndan il + ilçe seçerek eklersin. Panelde anlık sıcaklık, hissedilen, nem, rüzgâr, 5 günlük tahmin ve diğer şehirler görünür. |
| **Uygulamalar** | Başlat menüsü yerine tam ekran, aranabilir uygulama ızgarası (Dock'taki ilk simgeler). |
| **Denetim Merkezi** | Yumuşak açık/koyu tonlarda: Wi‑Fi / Bluetooth anahtarları, koyu mod ve şeffaflık, 16 hızlı kutucuk (Rahatsız Etmeyin, Gece Işığı, Pil Tasarrufu, Ekran Görüntüsü…), parlaklık ve ses kaydırıcıları, çalan müzik kontrolleri. |
| **Ayarlar** | macOS Sistem Ayarları düzeninde: açık/koyu mod, macOS vurgu renkleri, şeffaflık, Windows görev çubuğu (ortala, otomatik gizle), Dock ve menü çubuğu seçenekleri, kodla üretilen 6 özgün duvar kâğıdı, Windows ile başlatma. |

Tam ekran video, oyun veya sunum açıldığında Dock ve çentik kendiliğinden gizlenir (büyütülmüş
pencereden tam ekrana geçen tarayıcılar da algılanır). Bileşenler Windows'un açık/koyu moduna
otomatik uyar.

Oval yüzeylerin arkasında köşe kalmaması için Windows'un bulanıklık efekti (acrylic) kullanılmaz:
Windows bu efekti her zaman dikdörtgen çizer. Dock, duvar kâğıdının bulanık kopyasını yalnızca kendi
ovalinin içine boyar; çentik ve paneller dolu, kenarları yumuşatılmış yüzeylerdir.

## Güvenlik ve geri alma

- Yalnızca kullanıcının kendi ayarlarına (`HKEY_CURRENT_USER`) dokunur; yönetici izni gerekmez,
  sistem dosyalarına yama yapılmaz.
- İlk değişiklikten önce dokunulacak tüm değerler `%APPDATA%\Zarif\yedek.json` dosyasına
  kaydedilir. **Ayarlar → Geri Yükle** hepsini eski haline getirir.
- Zarif'ten çıkmak Windows ayarlarını değiştirmez; Dock ve çentik kapanır, gizlenen görev çubuğu
  geri gelir.
- Hatalar `%APPDATA%\Zarif\hata.log` dosyasına yazılır.

## Dosyalar

```
main.py                  giriş noktası
zarif/app.py             denetleyici, tepsi simgesi, tek kopya kontrolü
zarif/deck.py            Deck: robot simgesi, uygulama şeridi, uygulama paneli
zarif/robot.py           robotun çizimi ve animasyonu
zarif/dock_theme.py      Dock temaları ve temaya göre ikon işleme
zarif/dock.py            çubuk Dock
zarif/soft.py            yumuşak renk paleti ve çizim yardımcıları
zarif/winrt_bridge.py    medya ve Wi‑Fi/Bluetooth için WinRT köprüsü (isteğe bağlı)
zarif/notch.py           üst çentik
zarif/control_center.py  Denetim Merkezi
zarif/launchpad.py       Uygulamalar ekranı
zarif/weather.py         MGM istemcisi (il/ilçe listesi, son durum, 5 günlük tahmin)
zarif/weather_panel.py   hava durumu paneli
zarif/wallbg.py          Dock için bulanık duvar kâğıdı
zarif/system.py          ön plan / tam ekran / açık pencere izleyicisi
zarif/settings_window.py ayar penceresi
zarif/tweaks.py          Windows ayarları + yedek/geri yükleme
zarif/winapi.py          ctypes ile Windows API (ses, pil, pencereler, görev çubuğu, tam ekran)
zarif/icons.py           simge yükleme ve vektörel yerleşik simgeler
zarif/wallpapers.py      duvar kâğıdı üretici
zarif/theme.py           renkler ve stil
zarif/config.py          %APPDATA%\Zarif\config.json
```

## Tek .exe yapmak (isteğe bağlı)

```powershell
pip install pyinstaller
```

```powershell
pyinstaller --noconsole --onefile --name Zarif main.py
```

## Lisans

MIT — ayrıntılar için [LICENSE](LICENSE) dosyasına bak.
