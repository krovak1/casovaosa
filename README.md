# Časová osa

Kde jsem byl den po dni, na mapě OpenStreetMap a s vlastními fotkami. Pro Linux a Windows.

![Statistiky na ukázkových datech](docs/statistiky.png)

## Co umí
- **Sledování polohy:** aplikace pro Android zapisuje polohu sama a přes cloud ji pošle i sem; pozdější export z Googlu se s ní sloučí bez zdvojení
- **Domů:** tento den v historii, náhodné vzpomínky s přehráním fotek, zajímavosti ze statistik a z Wikipedie
- **Den po dni:** kalendář, trasa podle dopravy, přehrávání dne, fotky na trase, tento den v minulosti, export do GPX
- **Rok po roku:** celý rok přehraný na mapě den za dnem, výlety, měsíce, porovnání roků
- **Místa:** kdy jsem kde byl naposledy, všechny návštěvy, vlastní názvy, místa bez názvu se sama pojmenují podle OpenStreetMap
- **Fotky:** na mapě i v mřížce, z OneDrivu, pCloudu nebo ze složky v počítači
- **Statistiky:** po letech, měsících, dnech v týdnu a hodinách, doprava, čas doma a v práci, rekordy
- **Cloud:** databáze `casovaosa.db` ve složce, kterou si vyberete na OneDrivu, pCloudu nebo vlastním serveru (WebDAV). Počítače i [telefon](https://github.com/krovak1/casovaosa-android) si změny slučují

## Spuštění
- **Fedora:** `sudo dnf install ./casova-osa-*.rpm`
- **Debian, Ubuntu:** `sudo apt install ./casova-osa_*.deb`
- **Bez instalace:** `spustit.sh` na Linuxu, `spustit.bat` na Windows

## Odkud vzít historii
V telefonu s Androidem: Nastavení › Poloha › Služby určování polohy › Časová osa › Exportovat data. Na iPhonu: Google Mapy › profil › Nastavení › Osobní obsah. Soubor se načte v Nastavení aplikace. Umí i starší Takeout (`Records.json`, `2023_MAY.json` apod.), GPX a vlastní zálohu.

Každý další export se přidá k tomu, co už v databázi je.

## Soukromí
Data jsou jen v počítači, případně ve vlastním cloudu. Žádné služby ani API Google. OpenStreetMap dostává žádosti o výřezy mapy a souřadnice míst bez názvu, aby je šlo pojmenovat (jde vypnout). Česká Wikipedie dostává přibližnou polohu navštíveného místa kvůli zajímavostem na Domů, nikdy domova ani práce (jde vypnout). Aplikace dodržuje [pravidla služby Nominatim](https://operations.osmfoundation.org/policies/nominatim/): nejvýš 4 dotazy za minutu, na otevřený den nejvýš 1 za sekundu.

## Sestavení
`vse.sh` (Windows `vse.bat`) nahraje změny a zveřejní vydání. `build.sh` vytvoří DEB, RPM a balíček pro Arch, `build.bat` program a instalátor pro Windows. Testy: `python3 tests/test_vse.py`.

Licence GPL-3.0-or-later. Mapa používá Leaflet (BSD-2-Clause), data © přispěvatelé OpenStreetMap.
