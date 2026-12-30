# Surya 0.17.1 / PP-OCRv6 karşılaştırması (30 Aralık 2026)

Deneme betikleri; uygulama koduna bağlı değildir. RX 9060 XT + Ryzen 5 5600,
`onnxruntime-directml` 1.24.4, sayfalar uygulamadaki gibi 3× ölçekte.
Düzen modeli: PP-DocLayoutV3. Kitap metni ve sayfalar repoya konmadı.

## Hız ve bellek (motor ısındıktan sonra)

| | Surya 0.17.1 | PP-OCRv6 medium | PP-OCRv6 small |
|---|---:|---:|---:|
| Türkçe kitap sayfası, GPU (10 sayfa ort.) | 3,76 sn | 0,74 sn | 0,53 sn |
| Yoğun iki sütunlu İngilizce, GPU (3 sayfa ort.) | 18,5 sn | 2,1 sn | 1,5 sn |
| Başlangıç + ısınma, GPU | 48 sn | 7 sn | 3 sn |
| VRAM (koşu sonunda) | 6,1 GB | 7,7 GB | 3,8 GB |
| Türkçe kitap sayfası, CPU (4 sayfa) | ölçülmedi | 5,5-9,8 sn | 1,7-2,9 sn |
| Yoğun İngilizce, CPU (1 sayfa) | ölçülmedi | 28 sn | 6,7 sn |

## Türkçe doğruluk

Görüntüden elle yazılmış 3 sayfa (telefonla çekilmiş, düşük çözünürlüklü tarama):

| | Karakter hatası | Kelime hatası |
|---|---:|---:|
| Surya 0.17.1 | %0,53 | %3,2 |
| medium | %2,83 | %15,6 |
| medium, 6× ölçek + yalnızca Türkçe/İngilizce harfler | %2,01 | %11,4 |
| small | %2,90 | %16,5 |
| small, 4× ölçek + yalnızca Türkçe/İngilizce harfler | %2,55 | %14,1 |

Aynı metin bilgisayarda temiz basılınca (Times, 40 px): medium %0,08 / %0,6,
small %0,18 / %1,0. 18 px'te medium %0,71 / %4,6.

- Hatalar Türkçe harflerde toplanıyor: `ı→i`, `ğ→g`, `İ→I`, `rı→n`.
- Betik kaynaklı değil: RGB/BGR, tam genişlikte dolgu ve CPU aynı sonucu verdi.
- İki yoğun İngilizce sayfada (~1800 kelime) Surya'dan yaklaşık 20 kelimede ayrılıyor.
- İki sütunlu sayfalarda okuma sırası Surya ile aynı; dipnot, başlık ve sayfa no ayrılıyor.
- Boş sayfada Surya 4, medium 1 kelime uydurdu; small hiç uydurmadı.

## Sınırlar

Türkçe doğruluk tek bir kitabın 3 sayfasından; yüksek çözünürlüklü gerçek
Türkçe tarama denenmedi. 4× ve 6× ölçeğin süresi ölçülmedi.

## Çalıştırma

    python run_ppocr.py MODELLER cikti.json --size medium --device gpu sayfa.png ...
    python run_surya.py surya.json sayfa.png ...
    python compare.py surya.json cikti.json
