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
| `fixed_loose_passive` | Geniş call eğilimi, düşük sabit agresyon olasılıkları |
| `fixed_random` | Her yasal aksiyondan eşit olasılıkla seçim |

El gücüne bağlı profiller yalnızca kendi kapalı kartlarını ve açık board'u
kullanır. Sabit politika adaptasyonu reddeder; olasılıklı kararlar deney
planındaki role, tohuma ve ele bağlı RNG akışından tekrar üretilebilir.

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
