# Koltuk bazli rakip modeli

## Degisiklik

`opponent_model` artik her rakibin aksiyon sayacini `seat:<koltuk>` anahtariyla
ayri tutar. Karar verirken mevcut bahis turundaki en son bet/raise yapan rakibin
profili kullanilir; o turda henuz agresif aksiyon yoksa en son aksiyon yapan
rakip secilir. Ajanin bu turda kullanabilecegi bir rakip gozlemi yoksa onceki
`table`/heads-up profilinden yararlanir. Koltuk numarasi rakibin kimligi icin
kullanilir; ayni koltuktaki strateji elden ele degisebilir.

Degisiklik yalnizca rakip-model ajanini etkiler. Bandit'in mevcut rakip
gruplamasi korunmustur. Yeni oturum gozlemleri koltuk bilgisiyle kalici olarak
saklanir. Eski oturumlarda hangi koltuga ait oldugu bilinmeyen `table`
gozlemleri, o koltuk icin yeni gozlem olusana kadar yedek profil olarak
kullanilir; bu eski sayaclar uydurma koltuklara dagitilmaz.

## Kontrollu karsilastirma

Sentetik testte koltuk 2 icin 10 fold, koltuk 3 icin 10 bet ve ayni 20
aksiyonun havuzlanmis `table` kopyasi kullanilir. Ayni profilde toplamak
iki davranis arasindaki farki seyreltirken, koltuk 2 profili fold egilimine,
koltuk 3 profili bahis/yukseltme egilimine gore ayri ayarlanir. Test ayrica
mevcut turdaki son agresorun koltugunu secer, gerekcenin bu koltugu bildirdigini
ve durumun kayit/yukleme sonrasi korundugunu dogrular.

Bu, ozellik ve karar baglami karsilastirmasidir; kazanma gucu veya beklenen
deger iyilesmesi kaniti degildir. Performans iddiasi icin ayni ajan surumunun
havuzlanmis ve koltuk bazli politikalarini ayri gelistirme ve nihai test
tohumlariyla karsilastiran Faz 4 deneyi gerekir.

Hedefli testler:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_adaptive_agents.py tests\test_agents.py tests\test_api.py tests\test_simulation.py tests\test_benchmark.py
```
