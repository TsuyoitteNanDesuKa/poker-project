# A/B ve back-to-back: kesif olcumu

## Amac ve sinir

Bu, `heuristic` ile `tight_passive` mevcut profil tiplerini karsilastiran bir
**kesif deneyidir**; ayni ajanin eski/yeni surum testi veya Faz 4 kabul kaniti
degildir. Gelistirme tohumlari kullanilmistir; ayri nihai test tohumlari
calistirilmamistir. Ajan guclenmesi veya bu sonuclarin tum rakiplere
genellendigi iddia edilmez.

## Deney tasarimi

- 50 gelistirme tohumu (10000-10049), tohum ve karma basina 1056 el; iki
  karmanin her biri her iki profil icin oynanmistir. Toplam 211200 masa eli.
- Karma 1: random, heuristic, tight_passive. Karma 2: random, opponent_model,
  bandit. Ayni profil rakip olarak da secilebilse de ayri ajan ornegidir.
- Her iki profil icin ayni onceden uretilmis kartlar, koltuk/button sirasi ve
  rol bazli RNG girdileri kullanildi. Tum ajanlar adaptif, pencere 8 eldir.
- Hesaplama butceleri: arama 120 iterasyon, equity 60 ornek. Hesaplanan fark
  `tight_passive - heuristic` ve genel ortalama karmalara esit agirlik verir.
- %95 araliklar eslesmis tohum ortalamalariyla normal yaklasimdir; eller
  bagimsiz ornek sayilmaz. Karmalar arasinda ve baska analizlerde coklu
  karsilastirma duzeltmesi yoktur.
- Ortam: Python 3.13.15, Windows 11, Intel Family 6 Model 165. Iki deney ve
  test paketi ayni anda calistigindan asagidaki wall-clock karar sureleri
  yalnizca ortam kosullarindaki gozlemdir; yalitilmis gecikme kabul testi degildir.

## Eslesmis A/B sonuclari

| Karma | Heuristic fis/el | Tight-passive fis/el | Fark fis/el | Fark varyansi | %95 GA |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | +3.049 | -0.688 | -3.737 | 36.885 | [-5.420, -2.053] |
| 2 | +1.854 | -1.597 | -3.451 | 20.489 | [-4.706, -2.196] |
| Esit agirlikli genel | +2.451 | -1.143 | -3.594 | 15.974 | [-4.702, -2.486] |

Bu iki karmada ve bu kosullarda tight-passive daha dusuk getiri gostermistir.
Kabul sonucu `insufficient`: hem gelistirme grubu kullanilmistir hem de
karsilastirilan ajan anahtarlari farklidir. Faz 4 iyilesme esikleri icin ayri
test tohumlarinda ayni ajanin eski/yeni surumleri gerekir.

Heuristic icin 442013 karar, ortalama 0.074 ms/karar ve tohum p95 degerlerinin
medyani 0.155 ms; tight-passive icin 295846 karar, 0.066 ms/karar ve 0.137 ms.
Bunlar tum kararlarin birlestirilmis p95'i degildir ve eszamanli yuk nedeniyle
adil bir gecikme kiyaslamasi olarak yorumlanmamalidir.

## Back-to-back

Her tohum/karma icin heuristic kosusunun ilk 40 hedef ajan karari kaydedildi.
4000 kararin tamaminda kayitli heuristic ajan/tuner/RNG durumu geri
yuklendiginde orijinal karar yeniden uretildi. Bu bir eski/yeni karsilastirmasi
degil, replay kontroludur.

Ayni 4000 senaryo ve RNG girdisinde, her kararda **yeni** heuristic ve
tight-passive ajanlari kullanildiginda 1689 karar (%42.225) farkliydi. Bu
ornekler ilk kararlara agirlik verir; oran tum oyun durumlarina genellenemez.
Yeni ajan modu, canli kosudaki ogrenilmis durumlari kullanmaz.

Incelenebilir ornek: ilk karma, tohum 10000, el 0, koltuk 0; preflop elde
8 karo ve 2 kupa, board yok. Koltuk 2 raise, koltuk 3 fold sonrasi yasal
aksiyonlar fold, call (3) ve raise (2). Heuristic raise, tight-passive fold
secti. Iki karar da yasaldir; fark tek basina hata veya daha guclu karar
kaniti degildir. Her iki uygulama ortak hata da tasiyabilir.

## Tekrar uretim ve kaynak

Kod tabani commit `68f9e3f86d1d55243bdfc01bf5eaa7a5d7d733b1` ve deney
sirasindaki takip edilen diff SHA-256
`9533b28bbaa52db1b1c210faf89743a3fb052226f8b49fb9559336ec7f5ecdb7`;
Python kaynak ozeti
`63aab555f949905244828a6cbe08aa8e1fa75242e8aace7badc61492f56d8c81`.
Olcumun plani, ham sonuclari, karar ornekleri ve kaynak diff'i oturum
dosyalarinda saklanmistir. Dagitim kayitlari gizli kartlari da icerir.

Komutlar ve back-to-back kipleri icin [README](../README.md#eslesmis-holdem-deney-duzenegi)
belgesine bakin. Gercek surum karsilastirmasinda eski/yeni ajan disindaki
motor ve rakip kodunu sabitleyin; gelistirme sonrasi aday secimini kesinlestirip
ayri test tohumlariyla eslesmis kabul deneyini calistirin.
