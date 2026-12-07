# MCTS rollout: bagimsiz kabul ve back-to-back olcumu

## Kapsam ve deney tasarimi

Gelistirme sonrasi sabitlenen deneysel `heuristic` rollout ile mevcut
`random` rollout, ayni MCTS ajani ve ayni kaynak surumunde karsilastirildi.
Bu, ayri commit'ler degil, ayni ajan kodunun iki rollout secenegidir.
Gelistirmede kullanilmamis 42000-42049 test tohumlari, iki rakip karmasi ve
tohum/karma/surum basina 1056 el kullanildi: toplam 211200 masa eli. Her 96
elde rol/koltuk permutasyonlari ve button dengelidir. Plan onceden uretilmis,
ajan RNG akislari ve adaptasyon penceresi eslestirilmistir; farkli kararlar
sonraki oyun ve ogrenme yolunu degistirebilir.

- Karma 1: `random`, `heuristic`, `tight_passive`.
- Karma 2: `random`, `opponent_model`, `bandit`.
- Hedef MCTS icin **12 iterasyon**, equity butcesi 60 ve adaptasyon penceresi 8.
  Tum ajanlar adaptiftir; hedef disindaki ajanlar ve motor aynidir.
- Kaynak: `32b9bf9af60ea97390043c8b2d162c4daf8e20a9`, temiz takip edilen
  diff; Python kaynak SHA-256
  `ac4429e917bee66ba35c1ef4b8f4e3310167f5721c5903242d5f9dcb52189fea`.
  Python 3.13.15, Windows 11, Intel Core i5-10300H.
- %95 araliklar 50 eslesmis tohum ortalamasina normal yaklasimla hesaplanir;
  eller bagimsiz gozlem sayilmaz. Karmalar icin coklu karsilastirma
  duzeltmesi yoktur ve dengeli sabit sira zaman etkilerini yok etmez.

## A/B: aday eksi baseline

| Karma | Baseline fis/el | Aday fis/el | Fark fis/el | %95 GA |
| --- | ---: | ---: | ---: | ---: |
| 1 | -1.478 | -0.902 | +0.576 | [0.287, 0.865] |
| 2 | -1.533 | -0.928 | +0.605 | [0.310, 0.900] |
| Esit agirlikli genel | -1.505 | -0.915 | +0.590 | [0.392, 0.789] |

Genel fark varyansi 0.512'dir. Belirlenen +0.05 fis/el genel fark, sifirin
uzerinde genel GA alt siniri ve her karmada -0.05 uzerinde alt sinir
kosullari **bu deney kosullarinda** saglanmistir (`pass`).
Bu sonuc yalniz olculen rakipler ve 12 iterasyon icin kanittir; iki surumun
da ortalama getirisi negatiftir.

Baseline 221755 kararda ortalama 7.27 ms, aday 202286 kararda 10.77 ms
surmustur. Tohum/karma p95 degerlerinin medyani sirasiyla 11.00 ve 18.04 ms;
toplam wall-clock kosu sureleri 1874 ve 2396 saniyedir. Esit iterasyon esit
hesaplama maliyeti degildir; sureler sistem yukune baglidir. Urunun varsayilan
400 iterasyonundaki guc ve maliyet olculmediginden varsayilan rollout
degistirilmedi ve bu sonuc o butceye genellenmez.

## Back-to-back

Her test tohumu ve karmadan baseline'in ilk 12 hedef karari kaydedildi. Ajan,
tuner ve RNG durumu her kararda geri yuklenince 1200 baseline kararinin
tamami orijinaliyle eslesti. Ayni durumlarda aday 675 kararda (%56.25) farkli
yasal aksiyon secti. Bu ornek ilk kararlara agirlilik verir, tam mac
tekrari degildir ve karar farki tek basina hata veya guc kaniti degildir.

Incelenebilir ornek: karma 1, tohum 42000, el 0, koltuk 0; preflop 6 karo ve
4 karo, pot 16, call 2. Onceki aksiyonlar call, fold, raise, raise, call;
yasal aksiyonlar fold, call, raise. Baseline call, aday raise secti. Bu iki
karar da yasal; her iki surum ortak motor veya oracle hatasi tasiyabilir.
Tum farkli gorunur durum ornekleri
[karar karsilastirmasinda](../data/ai_testing/mcts_rollout_acceptance_decisions.json).

## Kanit ve yeniden uretim

[Baseline](../data/ai_testing/mcts_rollout_acceptance_baseline.json) ve
[aday](../data/ai_testing/mcts_rollout_acceptance_candidate.json) her tohum
icin getiri, denge, kaynak ve zaman bilgilerini saklar; gizli kartlar iceren
senaryo kayitlari bu dosyalardan cikarilmistir.
[Karsilastirma](../data/ai_testing/mcts_rollout_acceptance_comparison.json)
50 eslesmis farki, karmalari, araliklari ve kabul sonucunu icerir. Tam plan
ve ham karar kayitlari oturum dosyalarinda `mcts-acceptance` altindadir;
rakiplerin gizli kartlarini icerdiklerinden depoya eklenmemistir. Orijinal
plan SHA-256 `75e14e20995934059464c0bbfb13081da4423f6974d4fc299a955c5d5aa3af44`.
Planin byte ozeti uretim ortamina bagli olabilir; deney duzeneginin kendi
kanonik plan ozeti
`2ce67720da70ead58186ed216e87237061fdc0dfcd7e5311ac7799f4d8c40f83`
baseline ve aday kayitlarinda mevcuttur.

Kaynak commit'te asagidaki komutlarla tekrar uretilebilir. Kayitlar gizli
dagitim ve RNG durumlari icerir; guvenilir yerel bir konum kullanin.

```powershell
python -m poker.match.experiment plan --development-seeds 32100 32101 --test-seeds (42000..42049) --hands 1056 --opponents random heuristic tight_passive --opponents random opponent_model bandit --output plan.json
python -m poker.match.experiment run --plan plan.json --split test --agent mcts --label baseline-random --search-iterations 12 --equity-samples 60 --adapt-window 8 --capture-decisions 12 --output baseline.json
python -m poker.match.experiment run --plan plan.json --split test --agent mcts --label candidate-heuristic --search-iterations 12 --equity-samples 60 --adapt-window 8 --capture-decisions 12 --mcts-rollout heuristic --output candidate.json
python -m poker.match.experiment compare --baseline baseline.json --candidate candidate.json --output comparison.json
python -m poker.match.experiment replay-decisions --result baseline.json --agent mcts --label baseline-replay --state-mode captured --output baseline-replay.json
python -m poker.match.experiment replay-decisions --result baseline.json --agent mcts --label candidate-replay --state-mode captured --mcts-rollout heuristic --output candidate-replay.json
python -m poker.match.experiment compare-decisions --baseline baseline-replay.json --candidate candidate-replay.json --output decision-comparison.json
```

Sureler yeniden kosuda degisir. Test tohumlari artik tuketilmistir; bu
sonuclarla aday ayarlaniyorsa sonraki nihai degerlendirme icin yeni,
bagimsiz tohumlar ayrilmalidir.
