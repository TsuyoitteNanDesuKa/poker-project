# Sabit strateji rakip deneyleri

Faz 4b koşucusu, ürün ajan kataloğuna eklenmeyen yedi sabit Hold'em
politikasını mevcut ajanlara karşı deney ortamında çalıştırır. Bu politikalar
hedef ajanların davranışını ölçmek içindir; tek başlarına güçlü oyun oynadıkları
iddia edilmez.

## Profiller

| Anahtar | Sabit davranış |
| --- | --- |
| `fixed_bluffer` | El gücünden bağımsız, yasal olduğunda bet/raise; mümkün değilse check/call/fold geri dönüşü |
| `fixed_calling_station` | Yasal call, yoksa check; bet/raise yapmaz |
| `fixed_nit` | Zayıf elde fold, orta elde baskı altında fold, güçlü elde devam ve agresyon |
| `fixed_tag` | Dar aralık; zayıf elde fold, orta elde call/check, güçlü elde bet/raise |
| `fixed_lag` | El gücü kovasına bağlı sabit agresyon ve call olasılıkları |
| `fixed_loose_passive` | Geniş call eğilimi; yalnız güçlü kovada %20 agresyon denemesi |
| `fixed_random` | Her yasal aksiyondan eşit olasılıkla seçim |

El gücüne bağlı profiller yalnızca kendi kapalı kartlarını ve açık board'u
kullanır. Sabit politika adaptasyonu reddeder; olasılıklı kararlar deney
planındaki role, tohuma ve ele bağlı RNG akışından tekrar üretilebilir.
Kovalar ortak heuristic ölçümünde düşük `<0.25`, orta `0.25..<0.75`, yüksek
`>=0.75` olarak tanımlanır. Loose-passive için bu üç kovadaki agresyon
olasılıkları sırasıyla `(0, 0, 0.20)`, agresyon seçilmediğinde ve call
yasal olduğunda call olasılıkları `(0.85, 0.92, 0.98)` değerleridir.

## Tekrarlanabilir eşleştirilmiş deney

Önce geliştirme ve test tohumlarıyla, karşılaştırılacak üç ajanlı rakip
karışımlarını içeren bir plan üretin. Plan gerçek dağıtımları içerir; gizli kart
dağılımlarını depoda tutmayın veya commit etmeyin.

```powershell
.\.venv\Scripts\python.exe -m poker.match.experiment plan `
  --development-seeds 41001 41002 `
  --test-seeds 42001 42002 `
  --hands 96 `
  --opponents random heuristic tight_passive `
  --output $env:TEMP\poker-fixed-plan.json
```

Bir hedef ajan ve rakip profili için aynı planın aynı split'iyle baseline ve
treatment çalıştırın. `--policy` verilmemesi baseline'dır; treatment bir
rakibi seçilen sabit profille değiştirir. `--opponent-slot` sıfır tabanlıdır.

```powershell
.\.venv\Scripts\python.exe -m poker.match.fixed_strategy run `
  --plan $env:TEMP\poker-fixed-plan.json --split development `
  --target-agent heuristic --label baseline `
  --output $env:TEMP\poker-baseline.json

.\.venv\Scripts\python.exe -m poker.match.fixed_strategy run `
  --plan $env:TEMP\poker-fixed-plan.json --split development `
  --target-agent heuristic --policy fixed_bluffer --label bluffer `
  --output $env:TEMP\poker-bluffer.json

.\.venv\Scripts\python.exe -m poker.match.fixed_strategy compare `
  --baseline $env:TEMP\poker-baseline.json `
  --treatment $env:TEMP\poker-bluffer.json `
  --output $env:TEMP\poker-bluffer-comparison.json
```

Koşucu dağıtım planını doğrular, aynı rol RNG'lerini ve dengeli koltuk/button
permütasyonlarını kullanır. Karşılaştırma; tohum bazında eşleştirilmiş net fiş
farklarını ve %95 güven aralığını, aksiyonları sokak/el-gücü kovasına göre,
karar örneklerini (rakip kapalı kartları maskelenmiş) ve kaynak uyumluluğunu
raporlar.
Sokak numaraları `0=preflop`, `1=flop`, `2=turn`, `3=river` anlamına gelir.

`--adaptive-target` hedef ajanı adaptif çalıştırır. Tuner her elin ödülünü
biriktirir ve ilk güncellemesini ilk `--adapt-window` el sonunda uygular;
dolayısıyla bu ilk pencere başlangıç parametreleriyle oynanır.
`pre_update` ve `after_first_update` metrikleri, net getiri ve aksiyon
dağılımlarıyla ayrı raporlanır. Sonraki pencerede tuner güncellemeye devam eder;
bu, kararlı/nihai strateji ölçümü değildir.

## Yorumlama sınırları

- Eşleşmiş baseline ile yalnızca bir rakip profili değiştirilir.
- Davranış farkı ve kısa dönem getiri, ajan gücü ya da genellenebilir
  performans kanıtı değildir.
- İki geliştirme tohumu ve 96 el/tohum yalnızca boru hattı ve ilk davranış
  incelemesi içindir. Sonuç kabul ölçütünü karşılamaz; test split'i ayrı
  tutulmalı ve daha geniş örneklemle tekrarlanmalıdır.
- Her rapor kod kaynağı, plan özeti, Python/platform bilgisi ve eşleştirilmiş
  tohumları içerir. Ham plan gizli dağıtımları taşıdığı için yalnızca deney
  operatörünün geçici alanında kalmalıdır.

## Ilk kesif pilotu

Gelistirme split'inde `heuristic` hedef ajan, `random / heuristic /
tight_passive` rakip karisimi ve `opponent-slot=0` kullanildi. Iki tohumun her
birinde 96 el oynandi; treatment, ayni plandaki ilk `random` rakibin sabit
profille degistirilmesidir. Hedef ajan adaptif degildi. Asagidaki getiri
farklari treatment eksi eslesik baseline, fiş/el cinsindendir; %95 aralik,
iki tohum uzerinde normal yaklasimdir.

| Profil | Eslesik ortalama fark | %95 aralik | Sabit rakibin aksiyon sayilari |
| --- | ---: | ---: | --- |
| `fixed_bluffer` | -5.945 | [-6.981, -4.909] | bet 168, call 186, raise 590 |
| `fixed_calling_station` | -0.258 | [-4.755, 4.239] | call 858, check 302 |
| `fixed_nit` | -1.552 | [-1.593, -1.511] | call 2, check 19, fold 186, raise 18 |
| `fixed_random` | 0.000 | [0.000, 0.000] | bet 52, call 154, check 47, fold 152, raise 146 |

`fixed_random` ile baseline'daki random rakip ayni role/ele RNG akisini ve
yasal aksiyonlardan uniform secimi kullandigindan, pilotun 192 elinde oyuncu
ve aksiyon dizileri birebir ayniydi; kayit izindeki ajan etiketi dogal olarak
farklidir. Bu, eslestirme icin yararli bir kontrol sonucudur. Bluffer ve nit
farklari bu kucuk pilotta gozlenen birer davranis/getiri sonucudur; ajan gucu
veya genellenebilir performans kaniti degildir. Yalnizca iki tohum
kullanildigi icin normal yaklasimli araliklar ozellikle ihtiyatla
yorumlanmalidir. Test split'i bu pilotta kullanilmadi.

## Onceden sabitlenmis genisletilmis test tasarimi

Bu tasarim, asagida raporlanacak olcumden once sabitlendi. Amac agent gucunu
olcmek degil, sabit rakip karsisindaki davranis ve getiriyi betimlemektir.

- Hedef `heuristic`: adaptasyon kapali ve acik iki ayri kosul; tuner penceresi
  8 el. Hedef ve rakip ornekleri her tohum/karmada sifirlanir.
- Test tohumlari 43000-43011 (12 tohum), gelistirme tohumlari 41001-41002;
  tohum ve karma basina 192 el. Onceki pilotta kullanilmayan test tohumlari
  secildi. Sayilar Faz 4'teki guc kabul esiginden kucuktur; 192 el, 96 ellik
  koltuk/button/permutasyon blogunun iki katidir.
- Iki rakip karmasi: `random / heuristic / tight_passive` ve
  `random / tight_passive / loose_aggressive`. Rakipler adaptif degildir.
  Yedi politikanin her biri ilk `random` rolunun yerine tek tek konur.
- Her hedef durumu ve karmada ayni planla baseline ve yedi treatment oynanir.
  Toplam 73728 masa eli; ayni dagitim, role bazli RNG ve 24 koltuk
  permutasyonu kullanilir. Tekrarlanabilirlik icin bir baseline yeniden kosulur.
- Net fis/el farki treatment eksi baseline; %95 aralik bagimsiz tohum
  ortalamalariyla normal yaklasimdir, eller bagimsiz sayilmaz. Karmalarin
  genel ortalamasina esit agirlik verilir. Coklu karsilastirma duzeltmesi
  yoktur; sonuclar betimseldir.
- Hedef kararlarinin genel, sokak ve el-gucu kovasindaki sayimlari,
  karar ornekleri, sabit rakip aksiyonlari ve adaptif kosudaki ilk guncelleme
  oncesi/sonrasi pencereler raporlanir. Ilk sekiz el dengeli konum ornegi
  degildir; sonrasindaki pencere surekli adaptasyon icerir.
- Kaynak, plan ozeti, denge ve tekrar uretim kontrolleri kaydedilir. Gizli
  dagitim plani repo disinda tutulur; ciktilar gizli rakip kartlari icermez.
  Faz 4 iyilesme esikleri bu farkli rakip karsilastirmasina uygulanmaz.

## Genisletilmis test sonuclari

Onceden sabitlenen 73728 elin tamami tamamlandi; ilave olarak statik baseline
4608 elle tekrarlandi. Her kosuda rol/koltuk ve role gore button konumu sayilari
48'erdi; baseline tekrarinda her tohum/karmanin aksiyon izi ve hedef getirisi
birebir eslesti. `fixed_random` degisiminde her tohum/karmanin hedef aksiyon
sayimlari ve getirisi baseline ile ayniydi. Iz hash'leri ajan anahtari farki
yuzunden ayni olmak zorunda degildir.

| Sabit rakip | Statik fark fis/el [%95 GA] | Adaptif fark fis/el [%95 GA] |
| --- | ---: | ---: |
| Bluffer | -4.466 [-5.350, -3.583] | -7.140 [-8.664, -5.615] |
| Calling station | -1.252 [-2.036, -0.467] | -4.308 [-5.575, -3.041] |
| Nit | -0.561 [-1.066, -0.057] | -1.875 [-3.147, -0.603] |
| TAG | -1.421 [-2.195, -0.648] | -4.132 [-5.446, -2.819] |
| LAG | -1.405 [-1.878, -0.933] | -1.774 [-2.989, -0.559] |
| Loose-passive | -0.895 [-1.579, -0.211] | -2.578 [-3.609, -1.547] |
| Random | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] |

Statik baseline hedefin ortalama getirisi +0.352 fis/el, adaptif baseline'in
+4.049 fis/eldi; her biri iki karmaya esit agirlik verir. Ayni kararlara
kosullanmamis hedef aksiyon oranlarinda statik baseline'da fold %25.6 ve bet
%11.9, bluffer karsisinda fold %27.6 ve bet %9.0, calling station karsisinda
fold %18.9 ve bet %26.2 gozlemlendi. Adaptif baseline'da fold %11.4 ve bet
%16.2; bluffer karsisinda %11.9 ve %11.9, calling station karsisinda %8.0 ve
%31.4 idi. Bunlar tum kararlara gore oranlardir; yasal secenekler ve erisilen
oyun durumlari gruplar arasinda farkli oldugundan salt strateji degisimi diye
yorumlanamaz.

Adaptif bluffer kosusunda ilk guncelleme oncesinde 192 el ve fold %26.4,
sonrasinda 4416 el ve fold %11.5 gozlemlendi. Ilk pencere koltuk/button
bakimindan dengeli degildir; ikinci pencere boyunca yeni guncellemeler yapilir.
Bu nedenle iki pencere farki tek basina ogrenmenin veya iyilesmenin nedensel
kaniti degildir.

Yalnizca bir hedef ajan, iki rakip karmasi ve 12 tohum incelendi; normal
yaklasimli araliklar ve cok sayida karsilastirma kesin guc/ustunluk iddiasi
vermez. Test split'i burada aciklandigi icin ileride yapilacak ayarlama veya
model secimi icin artik bakilmamis nihai holdout sayilmamalidir.

**Tarihsel sozlesme acigi:** Bu olcumdeki `fixed_loose_passive` uygulamasi zayif ve orta kovalarda da
sirasiyla %2 ve %8 agresyon denemesi yapar; yol haritasinin yalnizca nadir
guclu-el agresyonu sozlesmesiyle uyusmuyordu. Buradaki tablo eski politikayi
betimler; sonraki duzeltilmis politika icin kanit olarak kullanilmamalidir.

Toplam aksiyon/sokak/el-gucu dagilimlari, karma ve tohum bazli net getiriler,
adaptasyon pencereleri ve maskelenmis karar ornekleri:
[test kaniti](../data/ai_testing/fixed_strategy_test_evidence.json).
Ham dagitim plani ve tum kosu ciktilari oturum dosyalarindadir.
Kaynak commit `3fc9eb35bf4be7b855831813ad281ffe831fa566`; deney sirasinda
takip edilen diff bostu. Python 3.13.15, plan SHA-256
`c002ecaf615b597253a11d2575f831be14930ab66db11e77f6f327b94814cddd`.

Tekrar uretim icin plan:

```powershell
.\.venv\Scripts\python.exe -m poker.match.experiment plan `
  --development-seeds 41001 41002 --test-seeds (43000..43011) `
  --hands 192 --opponents random heuristic tight_passive `
  --opponents random tight_passive loose_aggressive `
  --output $env:TEMP\poker-fixed-test-plan.json
```

Her profil ve hedef modu icin yukaridaki `run` ve `compare` komutlarini bu
planla ve `--split test` secenegiyle calistirin. Adaptif kipte hem baseline hem
treatment icin `--adaptive-target` kullanin. Sure olcumleri disindaki sonuclar
ayni kod surumunde tekrarlanabilir; plan dosyasi gizli dagitimlar icerir.

## Coklu sabit rakip kullanimi

Bir treatment'ta birden fazla rakip rolu, `--opponent-policy SLOT POLICY`
secenegi tekrar edilerek degistirilebilir. Slotlar `0, 1, 2` degerlerini
alir; ayni slot iki kez verilemez ve bu secenek tekli `--policy` ile
birlikte kullanilamaz.

```powershell
.\.venv\Scripts\python.exe -m poker.match.fixed_strategy run `
  --plan $env:TEMP\poker-fixed-test-plan.json --split test `
  --target-agent heuristic --label mixed `
  --opponent-policy 0 fixed_bluffer `
  --opponent-policy 1 fixed_calling_station `
  --opponent-policy 2 fixed_nit `
  --output $env:TEMP\poker-fixed-mixed.json
```

Baseline yine sabit rakip secenegi olmadan calistirilir ve mevcut `compare`
komutuyla karsilastirilir. Sonuc her slotun politikasini, aksiyonlarini ve
sokak/el-gucu dilimlerini ayri, toplam sabit rakip sayimlarini da birlikte
raporlar. Birden fazla rakip ayni anda degistigi icin elde edilen fark belirli
bir profile tek basina atfedilemez.

## Duzeltilmis loose-passive: onceden sabitlenen tekrar olcumu

Eski test tohumlari goruldugu icin yeni test tohumlari `44000..44011`,
gelistirme tohumlari `41001, 41002` olarak secildi. Eski genisletilmis deneyle
ayni iki rakip karmasi, hedef `heuristic`, 192 el/tohum/karma, role bagli RNG
ve 8 ellik adaptasyon penceresi kullanilacak. Her karma ve hedef kipinde ilk
`random` rakibin yerine yalnizca duzeltilmis `fixed_loose_passive` konulacak;
ayni planla baseline ve treatment oynanacak. Toplam 18432 el.

Tohum bazinda eslesmis treatment eksi baseline fis/el farki ve normal
yaklasimli %95 aralik, aksiyon dagilimlari ve ilk adaptasyon guncellemesi
oncesi/sonrasi pencereler raporlanacak. Bu betimsel tekrar eski politikanin
ayni planli A/B kiyaslamasi degildir ve ajan gucu kabul kaniti sayilmaz.

## Duzeltilmis loose-passive tekrar olcumu

Onceden belirtilen 18432 el tamamlandi; ilaveten statik treatment ayni planla
4608 el tekrarlandi ve her tohum/karmanin aksiyon izi, hedef aksiyon sayimlari
ve getirisi eslesti. Her kosuda rol/koltuk ve role gore button konumu sayilari
48'erdi.

| Hedef | Baseline fis/el | Treatment fis/el | Eslesik fark [%95 GA] |
| --- | ---: | ---: | ---: |
| Statik heuristic | +0.526 | +0.389 | -0.138 [-0.593, +0.317] |
| Adaptif heuristic | +3.623 | +2.017 | -1.606 [-3.005, -0.207] |

Iki karma esit agirliklidir; araliklar 12 bagimsiz tohumun eslesik
ortalamalarindan normal yaklasimla hesaplanir. Bu sonuclar yeni tohumlarla
random rakibin yerine duzeltilmis profilin konmasini betimler; eski politika
ile ayni tohumlarda bir A/B farki veya ajan gucu testi degildir.

Statik hedefin bet orani baseline'da %12.0, treatment'ta %23.3; fold orani
sirasiyla %24.1 ve %19.1'dir. Adaptif hedefte bet %15.5 ve %27.3, fold %13.7
ve %12.7'dir. Oranlar farkli dagilan oyun durumlarindaki tum kararlara gore
hesaplandigindan tek basina tepki veya nedensellik kaniti degildir. Sabit
rakibin statik treatment'taki 24344 kararinin 88'i bet, 285'i raise, 16780'i
call, 5699'u check ve 1492'si fold'dur.

Adaptif treatment ilk guncelleme oncesinde 192 el, sonrasinda 4416 el
icerir; sonraki pencerede tuner guncellemesi devam eder. Oncesi dengesiz koltuk
ornegidir ve iki pencerenin farki ogrenmenin nedensel kaniti degildir.
Faz 4 guc esikleri uygulanmamis, coklu karsilastirma duzeltmesi yapilmamistir.
Bu test tohumlari sonuc aciklandiktan sonra yeni bir nihai holdout degildir.

Detayli karma/tohum sonuclari, aksiyon dilimleri, adaptasyon pencereleri ve
maskelenmis karar ornekleri:
[tekrar olcum kaniti](../data/ai_testing/fixed_loose_passive_retest_evidence.json).
Ham dagitim plani ve tum kosular oturum dosyalarindadir. Kaynak commit
`97335bcb41a0b519f77c2391819c71a85f83f2cc`; takip edilen diff bostu,
Python 3.13.15, plan SHA-256
`acf19e6899231b4565bfa1013f3367fcc6acbcbb0bb5b74b7931280668c9c920`.
Plani yeniden uretmek icin genisletilmis deney komutundaki test tohumlarini
`(44000..44011)` ile degistirin. Ardindan statik ve adaptif hedeflerin her
birinde baseline ve `--policy fixed_loose_passive` treatment kosularini ayni
planla calistirip karsilastirin.

## Sabit rakip karmalari: onceden sabitlenen kesif tasarimi

- Hedef `heuristic`, statik ve adaptif iki kip; tuner penceresi 8 el. Test
  tohumlari `45000..45011`, gelistirme tohumlari `41001, 41002`; tohum ve
  temel rakip karmasi basina 192 el. Onceki test tohumlari kullanilmaz.
- Temel rakip karmalari onceki deneydeki gibi `random / heuristic /
  tight_passive` ve `random / tight_passive / loose_aggressive`. Sabit
  profili olmayan baseline ile iki treatment karsilastirilir:
  `bluffer / calling station / nit` ve `TAG / LAG / loose-passive`.
  Her treatment'ta uc rakip rolu de degisir.
- Her hedef kipi, temel karma ve tohum icin ayni plan, rol bazli RNG ve dengeli
  koltuk/button/permutasyonlar kullanilir. Toplam 27648 masa eli; bir treatment
  tekrarlanarak eylem izi ve getiri tekrar uretimi kontrol edilir.
- Iki karma esit agirlikli, tohum bazinda eslesik treatment-baseline fis/el
  farklari ve normal yaklasimli %95 aralik raporlanir. Hedefin ve her sabit
  rakip rolunun genel, sokak ve el-gucu dilimleri, maskelenmis karar ornekleri
  ve adaptasyon pencereleri de saklanir.
- Bu kesif, profil bazinda nedensel etki veya ajan gucu kabul testi degildir;
  ulasilan durumlar ve yasal aksiyonlar degisebilir, coklu karsilastirma
  duzeltmesi yoktur. Ilk adaptasyon penceresi dengeli pozisyon ornegi degildir.

## Sabit rakip karmalari: kesif sonuclari

Onceden belirtilen 27648 el tamamlandi. Ek olarak statik `bluffer / calling
station / nit` treatment'i 4608 elle tekrarlandi; her tohum/karmada iz, getiri
ve slot bazli aksiyon sayimlari ayniydi. Her kosuda rol/koltuk ve role gore
button konumu sayilari 48'erdi.

| Sabit rakip karmasi | Hedef | Baseline fis/el | Treatment fis/el | Fark [%95 GA] |
| --- | --- | ---: | ---: | ---: |
| Bluffer / calling station / nit | Statik | +0.424 | -1.810 | -2.234 [-3.546, -0.922] |
| TAG / LAG / loose-passive | Statik | +0.424 | -0.792 | -1.217 [-2.141, -0.292] |
| Bluffer / calling station / nit | Adaptif | +4.346 | -1.198 | -5.543 [-7.503, -3.584] |
| TAG / LAG / loose-passive | Adaptif | +4.346 | +0.069 | -4.277 [-5.985, -2.569] |

Fark treatment eksi baseline'dir. Iki temel karma esit agirlikla ayni tohum
icinde ortalanir; belirsizlik 12 tohum uzerinden normal yaklasimla hesaplanir.
Statik bluffer karmasinda fark birinci temel karmada -3.782, ikincide -0.686;
statik TAG karmasinda sirasiyla -2.479 ve +0.046 fis/eldi. Temel karmalarin
tum rakipleri degistiginden bu farklar tek bir sabit rakibin etkisi olarak
yorumlanamaz.

Hedef kararlarinin genel dagiliminda statik baseline bet %12.3, fold %24.4;
bluffer karmasi bet %8.1, fold %23.5; TAG karmasi bet %22.8, fold %19.6'dir.
Adaptif baseline bet %16.9, fold %11.0; bluffer karmasi bet %10.8, fold %14.3;
TAG karmasi bet %26.5, fold %12.5'tir. Bunlar degisen yasal secenekler ve oyun
durumlari uzerinden hesaplanan betimsel oranlardir; tek basina uyum veya hata
kaniti degildir.

Statik bluffer karmasinda calling station 27063 call ve 6474 check yapti;
nit 4598 fold, 516 raise, 246 call, 157 check ve 15 bet yapti. Diger profiller
ve adaptif kosullar dahil slot bazli toplam, sokak ve el-gucu dilimleri kanit
dosyasindadir. Adaptif treatment'larda ilk guncelleme oncesi 192, sonrasi
4416 el bulunur; ilk pencere dengeli koltuk ornegi degildir ve sonrasi
boyunca tuner degismeye devam eder.

Sonuclar bir hedef ajan, iki temel karma ve iki sabit rakip karmasiyla
sinirlidir. Normal yaklasim ve coklu karsilastirmalar nedeniyle araliklar
genellenebilir guc veya bireysel profil etkisi kaniti sayilmaz. Bu tohumlar
artik bakilmamis nihai holdout degildir.

Tohum bazli getiriler, denge sayimlari, aksiyon dilimleri ve maskelenmis karar
ornekleri: [karma deney kaniti](../data/ai_testing/fixed_strategy_mixed_evidence.json).
Ham dagitim plani ve tum kosular oturum dosyalarindadir. Kaynak commit
`b1dd8455030709a95094f53b33323a246d44c164`; takip edilen diff bostu,
Python 3.13.15, plan SHA-256
`76b15af8af4a250119bbc931310c161804b4d0cb971cbac7d73493080bc34f01`.
Yukaridaki iki temel karmali plan komutunda test tohumlarini `(45000..45011)`
olarak degistirip her iki hedef kipinde baseline ve iki treatment'i bu planla
yeniden calistirin; sabit rakip slotlari bu bolumdeki tasarimla aynidir.

## Fixed-random rakibin el-gucu dilimi

Eski genisletilmis test kaydi hedefin el-gucu dilimini iceriyordu; ancak
`fixed_random` rakibin el-gucu dilimi kaydedilmemisti. Bu dilim, orijinal
`43000..43011` planinin ayni dagitimlariyla, guncel gozlemleyici kullanilarak
yeniden olusturuldu. Statik/adaptif baseline ve treatment icin toplam 96
tohum/temel karma aksiyon izi ve hedef getirisi orijinal kayitlarla birebir
eslesti; toplam 18432 el yeniden oynandi.

| Hedef | Rakibin guc kovasi | Fold | Check | Call | Bet | Raise |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Statik | Dusuk | 239 | 11 | 231 | 4 | 169 |
| Statik | Orta | 3226 | 944 | 3185 | 860 | 2589 |
| Statik | Yuksek | 283 | 42 | 261 | 59 | 210 |
| Adaptif | Dusuk | 251 | 6 | 248 | 4 | 171 |
| Adaptif | Orta | 3481 | 856 | 3401 | 785 | 2639 |
| Adaptif | Yuksek | 292 | 47 | 284 | 58 | 218 |

Guc kovasi, rakibin yalnizca kendi kartlari ve gorunur board'u uzerinden
heuristic olcegiyle belirlenir. Bu olcek rastgele ajanin karar girdisi degil,
olcum amacli bir dilimdir. Sayimlar karar bazindadir; her kovada ulasilan
durumlar ve yasal aksiyonlar farkli oldugundan bunlar esit aksiyon yuzdeleri
beklentisiyle veya el gucune duyarli strateji kaniti olarak yorumlanmaz.
Yasal aksiyonlardan uniform secim sozlesmesi ayrica odakli testle dogrulanir.

Eslesik getiri farki iki kipte de tum tohumlarda sifirdir: orijinal baseline
rakibi de ayni role/ele bagli RNG ile uniform yasal secim yapan `random`
ajanidir. Bu, bagimsiz stratejiler arasi esdegerlik veya guc kaniti degil,
eslestirme kontroludur. Onceki test tohumlari zaten gorulmustur; bu islem yeni
bir holdout degerlendirmesi degildir.

Tohum/temel karma bazli eski ve yeni iz ozetleri, denge sayimlari ve eksik
dilim: [fixed-random kaniti](../data/ai_testing/fixed_random_strength_reconstruction.json).
Orijinal kaynak commit `3fc9eb35bf4be7b855831813ad281ffe831fa566`, yeniden
olusturma kaynak commit `478f08f3a5d6deda056928cd6079ab5480b682e8`; iki
kosuda da takip edilen diff bostu. Orijinal plan SHA-256
`c002ecaf615b597253a11d2575f831be14930ab66db11e77f6f327b94814cddd`.

## Yedi profil kabul kaniti: son gozden gecirme

Iki hedef kipinde de her profil icin legal aksiyon sozlesmesi testi, 12 tohumlu
tek-profil eslesik baseline raporu, maskelenmis iki hedef-karar ornegi ve
tohum bazli net fis farki/%95 GA bulunuyor. Rakiplerin kendi aksiyonlarini
sokak ve guc kovasina ayiran karmali masa kaniti da tamamlandi. Asagidaki
kovalar, her kipte iki karmadaki 24 tohum/karma kosusundan toplanan rakip
karar adetleridir (low / medium / high):

| Profil | Statik low / medium / high | Adaptif low / medium / high |
| --- | ---: | ---: |
| Bluffer | 685 / 22881 / 2262 | 733 / 26004 / 2517 |
| Calling station | 959 / 29744 / 2834 | 989 / 32146 / 3009 |
| Nit | 440 / 4315 / 777 | 440 / 4311 / 762 |
| TAG | 491 / 24034 / 2777 | 493 / 25508 / 2846 |
| LAG | 614 / 18699 / 2054 | 636 / 19832 / 2106 |
| Loose-passive | 766 / 22021 / 2412 | 810 / 22816 / 2447 |
| Random | 654 / 10804 / 855 | 680 / 11162 / 899 |

Tum profillerde uc guc kovasi ve dort sokagin sayimlari var; sokak ve guc
dilimlerinin toplami ayni aksiyon adedine esit. `fixed_random` satirlari
orijinal tohum/aksiyon izleri birebir dogrulanan yeniden olcumden gelir;
diger profillerin kovaya gore sayimlari, uc sabit rakibin birlikte
degistirildigi iki karmali deneylerden gelir. Bu son sayimlar aksiyon
sozlesmesi kapsami icin kanittir; karmadaki diger rakiplerden bagimsiz,
tek-profil nedensel etkisi olarak kullanilamaz.

Tek-profil raporlari karar orneklerini hedef ajanin bakisindan verir ve
rakiplerin kapali kartlarini maskeler. Sabit rakibin kendi durum/aksiyon
ornegi rapor artifact'lerinde ayri kaydedilmemistir; profilin karar
sinirlari ve olasiliklari odakli testlerde dogrudan dogrulanir. Bu sinir,
gizli bilgi veya Faz 4b kabul olcumunu etkilemiyor.

**Karar:** Faz 4b davranis testi kabul kosullari karsilanmistir: yasal davranis
testleri, tekrarlanabilirlik/koltuk-button dengesi, tohum bazli eslesik rapor,
sokak/guc dilimleri ve maskelenmis hedef karar ornekleri mevcut. Bu, sabit
ajanlarin gucunu veya genel performans iyilesmesini kanitlamaz. Sayilar
betimseldir; coklu karsilastirma duzeltmesi yoktur ve Faz 4'teki 50 tohum x
1000 el guc kabulunun yerine gecmez.

Dayanaklar: [tek-profil test kaniti](../data/ai_testing/fixed_strategy_test_evidence.json),
[karma masa kaniti](../data/ai_testing/fixed_strategy_mixed_evidence.json),
[random profilinin iz-eslemeli kaniti](../data/ai_testing/fixed_random_strength_reconstruction.json),
[davranis testleri](../tests/test_fixed_strategy.py).
