# Baglamsal bandit: gelistirme olcumu

## Aday ve karsilastirma siniri

Yeni `contextual_bandit` ajani, mevcut `bandit` secenegini degistirmeden
deneysel olarak eklenmistir. UCB profilleri rakip anahtari, button'a gore
goreli koltuk ofseti ve bahis turu (`street`) ile indekslenir. Bir el icinde
her gorulen baglam ilk secilen profili kullanir; settlement'taki el basi net
getiri, o elde kullanilan her baglam/profil koluna bir kez yazilir. Birden
cok baglamin ayni el sonucunu almasi, bu gozlemleri birbirinden bagimsiz
yapmaz.

Kontrollu testte ayni rakibe ait iki street/konum icin ayri odul gecmisi
verilir. Baglamsal ajan her baglamda ayri UCB secimi yapar; mevcut bandit
tek rakip anahtari altinda tek profili secmeye devam eder. Test secim,
aksiyon yasalligi ve secili baglamlarin el ortasinda kayit/yukleme sonrasi
odul almasini kontrol eder. Bu mekanizma testi guc veya gercek masa
performansi kaniti degildir.

## Eslesmis gelistirme pilotu

- Gelistirme tohumlari 33000-33007; iki dort kisilik rakip karmasi; tohum ve
  karma basina 192 el. Her ajan icin toplam 3072 masa eli.
- Karma 1: random, heuristic, tight_passive. Karma 2: random,
  opponent_model, bandit.
- Ayni plan ve dengeli dagitim/koltuk/button sirasiyla `bandit` ve
  `contextual_bandit` karsilastirildi. Fark, aday eksi baseline olarak
  hesaplandi; genel ortalama karmalara esit agirlik verdi.
- %95 araliklar sekiz eslesmis tohum ortalamasinda normal yaklasimdir.
  Orneklem kucuk, karmalar icin coklu karsilastirma duzeltmesi yoktur.
  Karar sureleri wall-clock gozlemidir.

| Karma | Aday - baseline, fis/el | %95 GA |
| --- | ---: | ---: |
| 1 | +0.388 | [-1.701, 2.477] |
| 2 | -1.684 | [-3.978, 0.611] |
| Esit agirlikli genel | -0.648 | [-2.108, 0.813] |

Baseline ortalamasi -1.015, aday -1.663 fis/el gozlenmistir. Aralik sifiri
icerir; sonuc `insufficient`tir. Bu kucuk gelistirme pilotu aday aleyhine
kesin kanit veya urun kararini desteklemez.

Baseline 9045 kararda ortalama 0.142 ms/karar ve tohum/karma p95 medyani
0.338 ms; aday 7167 kararda 0.160 ms/karar ve 0.375 ms olmustur. Toplam
wall-clock sureleri 19.14 ve 17.44 saniyedir; aday daha az karar vermis oldugu
icin toplam sureler dogrudan karsilastirilamaz. Izole veya sabit islem butceli
gecikme testi yapilmamistir.

Ilk 12 kararlik fresh back-to-back tekrarinda 192 senaryoda sifir karar farki
goruldu. Her senaryo bagimsiz, ogrenilmemis ajanla ve ayni RNG durumuyla
basladigi icin iki UCB de ayni acik profili secmistir. Bu sonuc ogrenilmis
baglamsal politikalari karsilastirmaz ve ajanlarin genel olarak ayni oldugunu
gostermez.

Kabul kosullari saglanmadi: bu gelistirme kosusu yalniz 8 tohum ve 192 el
kullandi, ayrica ayni ajanin eski/yeni surumu degil iki farkli ajan anahtari
karsilastirildi. Ayrilmis test tohumlari 43000-43049 calistirilmadi. Guclenme
iddiasi icin once aday ve odul atif yontemi gelistirmede sabitlenmeli, sonra
Faz 4 eslesmis kabul deneyi uygulanmalidir.

Tekrar uretim plani ve ham sonuclar oturum dosyalarindaki
`contextual-bandit-pilot` klasorunde saklanmistir. Bu dosyalar dagitim/gizli
kart bilgilerini icerir. Deney commit `bf2ca79f0bfde90edf259b8658131e88f51da355`
uzerindeki kodla calismistir; deney anindaki kaynak diff SHA-256
`94ad8006fcb75fbc8434ed09e2ba7539d209efb6447397f06ea51cb3bc931db0`,
Python kaynak SHA-256
`d0e7f563a72e13b51d02ca4efdfa349117fc05f2eda47edc3106fb9da2551a6c`.
