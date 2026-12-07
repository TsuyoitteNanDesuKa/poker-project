# MCTS rollout: gelistirme olcumu

## Amac ve sinir

Mevcut rastgele rollout ile deneysel kural destekli rollout karsilastirildi.
Bu bir **gelistirme deneyidir**, bagimsiz kabul testi veya guclenme kaniti
degildir. Urun varsayilani rastgele rollout olarak kalir.

Ilk inceleme iki gelistirme tohumu ve karma basina 96 elle yapildi. Ardindan
asagidaki daha genis kesif kosuldu; iki sonucun da secim ve yorumunda gelistirme
verisi kullanildigi icin hicbiri nihai test olarak kullanilamaz.

## Deney tasarimi

- Sekiz yeni gelistirme tohumu (32000-32007), iki rakip karmasi ve
  tohum/karma basina 192 el: surum basina 3072 masa eli.
- Karma 1: random, heuristic, tight_passive. Karma 2: random, opponent_model,
  bandit. Tum ajanlar adaptif, pencere 8 eldir.
- Ayni plan, dengeli koltuk/button sirasi ve rol bazli RNG girdileri kullanildi.
  Aday-baseline farki `heuristic rollout - random rollout`; genel sonuc karmalara
  esit agirlik verir. Ayni seed, farkli karar veya adaptasyon yollarini
  ayni yapmaz.
- Her iki MCTS icin 12 arama iterasyonu kullanildi; bu dusuk butce urun
  varsayilani olan 400 iterasyonu temsil etmez. Aday yalniz hedef MCTS'in
  rollout politikasini degistirir; diger ajanlar aynidir.
- %95 araliklar eslesmis tohum ortalamalarinda normal yaklasimdir. Sekiz
  tohumda yaklasim ozellikle belirsizdir; karmalar icin coklu karsilastirma
  duzeltmesi yoktur. Eller bagimsiz ornek sayilmaz.
- Kosular ayni kaynak surumunde, farkli rollout secenekleriyle sirali yapildi.
  Python 3.13.15 ve Windows kullanildi. Sureler wall-clock gozlemleridir;
  esit iterasyon esit islemci maliyeti veya esit gecikme demek degildir.

## Eslesmis A/B sonuclari

| Karma | Aday - baseline, fis/el | %95 GA |
| --- | ---: | ---: |
| 1 | +0.237 | [-0.647, 1.120] |
| 2 | +0.749 | [-0.239, 1.736] |
| Esit agirlikli genel | +0.493 | [-0.162, 1.147] |

Genel baseline -1.101, aday -0.608 fis/el gozlenmistir. Genel aralik sifiri
icerir ve kabul durumu `insufficient`tir: gelistirme tohumlari, sekiz tohum
ve 192 el nihai kabul kosullarini karsilamaz. Adayin daha guclu oldugu
sonucuna varilamaz.

Baseline icin 6189 karar, ortalama 7.27 ms/karar ve tohum/karma p95
degerlerinin medyani 11.01 ms; aday icin 5832 karar, 10.95 ms/karar ve
18.66 ms. Toplam kosu sureleri sirasiyla 51.23 ve 69.34 saniyedir.
Karar sayilari farklidir; bu sayilar tum kararlarin birlestirilmis p95'i
veya izole CPU/kaynak olcumu degildir. Sabit zaman butceli veya kaynaklari
kontrol edilmis karsilastirma yapilmamistir.

## Back-to-back ve regresyon

Her tohum/karma kosusunun ilk 12 hedef ajan karari kaydedildi. Rastgele
rollout ile kayitli ajan/tuner/RNG durumu geri yuklenince 192 kararin
tamami orijinal karari yeniden uretti. Ayni kayitli durumlarda kural
destekli rollout 115 kararda (%59.90) farkli aksiyon secti. Ilk kararlara
agirlik veren bu ornek tum oyun durumlarini temsil etmez; fark tek basina
dogruluk veya guc kaniti degildir. Tekrar her kararda kayitli durumu geri
yukler, tum ogrenme yolunu yeniden canlandirmaz.

Ayrica ilk iki tohumlu pilotta eski commit'ten kaydedilen 48 kararin tamami
yeni kodun varsayilan rastgele rollout'u ile yeniden uretildi; bu kontrol
yalniz incelenen durumlar icin gecerlidir.

## Tekrar uretim ve sonraki adim

Her iki genisletilmis gelistirme kosusu commit
`b681648708798f612cd83ac632159006f2329f2f` uzerindeki deneysel diff ile
yapildi. Olcum anindaki takip edilen diff SHA-256
`d083c4b89c504abc6ab1c2b2ed82ec13856e03304339aad94cfe8343a502ba6f`;
Python kaynak SHA-256
`ee7bb08bc76398e6824007b763503a16f89691ecfe9859ccd04842cec8ee8e1b`.
Plan, ham sonuclar, karar kayitlari ve olcum anindaki kaynak diff'i oturum
dosyalarindaki `mcts-rollout-pilot` klasorunde saklanmistir. Plan ve karar
kayitlari gizli kartlari da icerir.

Aday ve butce gelistirme sonrasinda sabitlenmeli; maliyet/fayda incelendikten
sonra ayri nihai test tohumlariyla Faz 4 kabul deneyi uygulanmalidir: en az
50 bagimsiz tohum ve tohum/karma basina en az 1000 el, genel fark >= +0.05
fis/el, genel %95 GA alt siniri > 0 ve her karmada alt sinir >= -0.05.
Gelistirme planinda ayrilan 42000-42049 test tohumlari daha sonra bagimsiz
[kabul deneyi](MCTS_ROLLOUT_ACCEPTANCE.md) icin kullanildi.
Komutlar ve karar tekrari icin [README](../README.md#eslesmis-holdem-deney-duzenegi)
belgesine bakin.
