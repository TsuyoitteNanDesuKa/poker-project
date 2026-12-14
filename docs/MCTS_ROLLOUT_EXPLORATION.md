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

## Farkli iterasyon ve nominal sure butceleri: gelistirme taramasi

Mevcut 12 iterasyonlu bagimsiz kabul sonucu daha yuksek butcelere veya esit
maliyete genellenemez. Bu taramada random rollout baseline ve heuristic
rollout ayni dagitimlar ve rol/ajan RNG tohumlariyla karsilastirildi.
Tum kosular gelistirme grubundadir; rakip karmalari yukaridaki iki karmadir.

- 12 ve 32 iterasyon ile nominal 8 ve 20 ms arama butceleri icin tohumlar
  97000-97007, tohum/karma/surum basina 192 el; her surum icin 16 kosu.
- 400 iterasyon pilotu icin farkli tohumlar 99000-99001 ve 96 el kullanildi;
  her surum icin dort kosu. Iki tohumlu aralik ozellikle guvenilmezdir.
- Tum varyantlar commit `af26ecdb165451ed53d811aafa8a65cde4244fbb`,
  Python 3.13.15 / Windows 11, adaptasyon penceresi 8 ve ayni plan/rol
  dengesiyle sirali kosuldu. Test gruplari 98000-98049 ve 99500-99501
  calistirilmadi.
- Onceden belirlenen nihai teste ilerletme kosulu: genel %95 GA alt siniri
  sifirdan buyuk ve her karma alt siniri en az -0.05. Sure butceli kosular
  ayrica deterministik olmadiklari icin mevcut tekrar uretilebilir kabul
  olcutune uygun degildir. Buradaki tum %95 GA'lar kucuk tohum ornekleminde
  normal yaklasimdir; tekrarli deneme/karmalara gore duzeltilmemistir.

| Butce | Baseline | Aday | Fark [%95 GA], fis/el | Karma 1 fark [%95 GA] | Karma 2 fark [%95 GA] |
| --- | ---: | ---: | --- | --- | --- |
| 12 iterasyon | -1.566 | -0.790 | +0.776 [+0.252, +1.300] | +0.324 [-0.413, +1.060] | +1.229 [+0.756, +1.701] |
| 32 iterasyon | -1.057 | -0.852 | +0.205 [-0.338, +0.748] | +0.227 [-0.599, +1.053] | +0.183 [-0.313, +0.679] |
| 8 ms nominal arama | -1.343 | -0.674 | +0.669 [-0.133, +1.471] | +0.169 [-0.519, +0.857] | +1.169 [+0.044, +2.293] |
| 20 ms nominal arama | -1.353 | -0.980 | +0.374 [-0.127, +0.874] | +0.353 [-0.454, +1.161] | +0.394 [-0.221, +1.008] |
| 400 iterasyon, 2 tohumlu pilot | -0.740 | -0.484 | +0.255 [-0.490, +1.000] | +0.109 [-0.146, +0.365] | +0.401 [-1.345, +2.147] |

12 iterasyondaki genel sinyal pozitif olsa da ilk karmaninin alt siniri
-0.05'in altindadir; diger kosullar da ilerletme kosullarini saglamaz.
Dolayisiyla bu yeni butce calismasi icin final testi calistirilmadi. Bu,
12 iterasyonda daha once ayri tohumlarla gecilen
[bagimsiz kabul deneyini](MCTS_ROLLOUT_ACCEPTANCE.md) gecersiz kilmaz.
Iki tohumlu 400 iterasyon pilotu, urun varsayilani icin guc veya regresyon
karari vermeye yeterli degildir.

### Gozlenen sure ve tamamlanan is

| Butce | Ortalama karar ms, baseline / aday | Tohum/karma p95 medyani ms, baseline / aday | Ortalama tamamlanan simulasyon, baseline / aday |
| --- | ---: | ---: | ---: |
| 12 iterasyon | 7.817 / 11.765 | 12.329 / 20.440 | 12 / 12 |
| 32 iterasyon | 20.924 / 28.664 | 31.239 / 47.681 | 32 / 32 |
| 8 ms nominal arama | 8.493 / 8.859 | 9.329 / 10.693 | 17.35 / 12.55 |
| 20 ms nominal arama | 20.556 / 20.987 | 21.294 / 22.766 | 39.58 / 29.96 |
| 400 iterasyon pilotu | 219.307 / 284.065 | 337.315 / 432.019 | 400 / 400 |

Sure butcesi yalniz arama dongusunun baslangicinda baslar, en az bir
simulasyon tamamlanir ve devam eden simulasyon kesilmez. `act` dis gozlemi
kurulum ve bitis maliyetlerini de kapsar: bu deneyde 8 ms'de 6357/6357
baseline ve 6301/6301 aday karari, 20 ms'de 5631/5631 ve 5544/5544 karar
nominal butceyi asti. Bu, kesin gecikme siniri veya esit CPU maliyeti
olmadigini gosterir. Ortalama simulasyon sayisi arama yapilan kararlar
uzerinden, sure ise tum hedef kararlar uzerinden hesaplandi; p95 degerleri
birlesik global p95 degil, kosu-basi p95'lerin medyanidir.

Saat/sistem yuku iterasyon sayisini ve karar yolunu degistirebildigi icin
sure butceli kosular bit-bit tekrar uretilemez; karar yakalama/tekrar ve
deterministik kabul icin desteklenmez. Bu nedenle butun bu sonuclar yalnizca
kesiftir. Urun varsayilani random rollout / 400 iterasyon kalir.

Gizli dagitim veya karar senaryosu icermeyen ham kosular ve karsilastirmalar:

| Butce | Baseline | Aday | Karsilastirma |
| --- | --- | --- | --- |
| 12 | [random](../data/ai_testing/mcts_budget_dev_iter12_random.json) | [heuristic](../data/ai_testing/mcts_budget_dev_iter12_heuristic.json) | [farklar](../data/ai_testing/mcts_budget_dev_iter12_comparison.json) |
| 32 | [random](../data/ai_testing/mcts_budget_dev_iter32_random.json) | [heuristic](../data/ai_testing/mcts_budget_dev_iter32_heuristic.json) | [farklar](../data/ai_testing/mcts_budget_dev_iter32_comparison.json) |
| 8 ms | [random](../data/ai_testing/mcts_budget_dev_time8_random.json) | [heuristic](../data/ai_testing/mcts_budget_dev_time8_heuristic.json) | [farklar](../data/ai_testing/mcts_budget_dev_time8_comparison.json) |
| 20 ms | [random](../data/ai_testing/mcts_budget_dev_time20_random.json) | [heuristic](../data/ai_testing/mcts_budget_dev_time20_heuristic.json) | [farklar](../data/ai_testing/mcts_budget_dev_time20_comparison.json) |
| 400 pilot | [random](../data/ai_testing/mcts_budget_dev_iter400-pilot_random.json) | [heuristic](../data/ai_testing/mcts_budget_dev_iter400-pilot_heuristic.json) | [farklar](../data/ai_testing/mcts_budget_dev_iter400-pilot_comparison.json) |

Tekrar uretim ornegi (plan gizli dagitimlar icerir; guvenilir yerel konumda
uretilmeli ve korunmalidir):

```powershell
python -m poker.match.experiment plan --development-seeds (97000..97007) --test-seeds (98000..98049) --hands 192 --opponents random heuristic tight_passive --opponents random opponent_model bandit --output plan.json
python -m poker.match.experiment run --plan plan.json --split development --agent mcts --label random --search-iterations 12 --mcts-rollout random --mcts-time-budget-ms 8 --output random.json
python -m poker.match.experiment run --plan plan.json --split development --agent mcts --label heuristic --search-iterations 12 --mcts-rollout heuristic --mcts-time-budget-ms 8 --output heuristic.json
python -m poker.match.experiment compare --baseline random.json --candidate heuristic.json --output comparison.json
```

Sureli kosu tekrarinda sonuc ve sureler degisir. Yeni aday seciminde bu
gelistirme verisi kullaniliyorsa bagimsiz, kullanilmamis test plani
olusturulmalidir; test sinifi ve en az 50 x 1000 el kosullari korunmalidir.

## Max-n dugum secimi: 400 iterasyon gelistirme taramasi

MCTS'in cok oyunculu agac secimi icin `max_n` politikasi gelistirme
verisinde, urun varsayilani olan 400 iterasyonla sinandi. Baseline her
rakibi hedef oyuncunun getirisini dusurmeye calisan bir koalisyon gibi
modeller (`coalition`); aday ise her agac dugumunde siradaki oyuncunun kendi
beklenen getirisini en yuksek yapan aksiyonu secer (`max_n`). Random rollout,
adaptasyon penceresi, plan ve arama butcesi sabit tutuldu; yalniz hedef MCTS
secim politikasi degistirildi.

- Tohumlar 100100-100107; her tohum/karmada 192 el. Iki karma: random,
  heuristic, tight_passive ve random, opponent_model, bandit.
- Dengeli, eslesmis planla politika basina 16 kosu / 3072 el yapildi.
  Genel olcum, her karma agirligina esit olacak sekilde seed seviyesinde
  eslesti.
- Gelistirmeden bagimsiz aday secimine gecis kapisi onceden belirlendi:
  genel fark en az +0.05 fis/el, genel %95 GA alt siniri > 0 ve her
  karmaninin alt siniri >= -0.05 olmaliydi.
- Iki kosu da commit `400a40a3748f1f9242767097984fd29bad4fb884` ve ayni
  calisma agaci diff/hash ozetiyle yapildi. Kaynak diff SHA-256
  `d85d12e11d7c8bd84d427d16f44907c302ac30fad2b1ca842643beda0d1c1553`;
  Python kaynak SHA-256
  `4d39938e0dc0dc1c5bfd332143cbf6d65b41503e3069b67442d47259c490a08a`.
- Araliklar sekiz eslesmis tohum ortalamasinda normal yaklasimdir; az tohum
  ve coklu karma karsilastirmalari nedeniyle kesifsel ve belirsizdir.

| Olcum | coalition baseline | max_n aday | max_n - coalition |
| --- | ---: | ---: | ---: |
| Karma 1, fis/el | -0.777 | -1.086 | -0.309 [-0.787, +0.169] |
| Karma 2, fis/el | -0.588 | -1.076 | -0.488 [-1.170, +0.194] |
| Esit agirlikli genel, fis/el | -0.682 | -1.081 | -0.399 [-0.708, -0.089] |

Ongorulen ilerletme kosulu saglanmadi: genel fark negatiftir, %95 GA sifirin
altindadir ve iki karmanin da nokta tahmini negatiftir. Bu nedenle test
tohumlari calistirilmadi; max-n guclenme gostermedi ve varsayilan
`coalition` olarak kalir. Bu gelistirme sonucu Phase 4 Hold'em gucunun
bagimsiz kabul olcumunun yerine gecmez.

Baseline 4025 hedef karari ve toplam 970.7 saniye, aday 4700 karari ve
1009.6 saniye kaydetti. Karar-basi ortalama sureler sirasiyla 239.3 ms ve
213.2 ms, kosu p95 medyanlari 395.2 ms ve 457.2 ms idi. Karar sayilari ve
oyun yollari farkli oldugu, sureler wall-clock oldugu icin surelerden
algoritmanin maliyet avantaji cikarilamaz.

Tekrar uretim plani gizli dagitimlari icerir; olcumde kullanilan JSON plan
ve sonuc dosyalari oturumun ozel dosyalarinda tutulmustur. Yeni gelistirme
tohumlariyla tekrar icin yukaridaki tohum araligini, 192 eli, iki rakip
karmasini ve her kosuda `--search-iterations 400` secenegini kullanin.
