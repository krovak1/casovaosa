# Změny

## 1.2.2
- Android: databáze i fotky z pCloudu fungují, dřív to končilo chybou „Neplatná hodnota“

## 1.2.1
- Domů: karta „Nyní se nacházíte“ s malou mapou, v telefonu živě ze sledování
- Den po dni: tlačítko Dnes
- Nastavení: Výchozí cloud (OneDrive, pCloud, WebDAV), kam se databáze polohy ukládá sama, stejně jako v AudioForge a Kinosálu

## 1.2.0
- Telefon umí polohu zapisovat sám na pozadí: pobyty, cesty i čím jste jeli. GPS se zapíná jen cestou, na místě hlídá pohyb úsporné čidlo
- Zapsané dny se samy ukládají do cloudu
- Co aplikace nepozná (autem, nebo autobusem, který obchod), na to se jednou za čas zeptá na kartě Domů
- Každý pobyt i cestu jde opravit v Dni po dni, i u historie z Googlu
- Pozdější export z Googlu se s vlastním záznamem sloučí a nic se nezdvojí

## 1.1.0
- Nová karta Domů: Tento den v historii, náhodné vzpomínky na výlety, dny, měsíce a místa s přehráním fotek přes celé okno
- „Víte, že…“: zajímavosti z vlastních statistik a z Wikipedie k místům, kde jste byli (jde vypnout v Nastavení)
- Nová karta Rok po roku: celý rok se přehraje na mapě den za dnem, výlety zpomalí a mapa za nimi popojede

## 1.0.3
- Místa bez názvu se po načtení historie sama pojmenují podle OpenStreetMap, postupně od nejnavštěvovanějších
- Otevřený den má přednost, jeho místa se pojmenují během chvilky
- Doplňování jde vypnout v Nastavení
- Vlastní název místa se při synchronizaci neztratí

## 1.0.2
- Fotky jsou vidět hned po nalezení, čas a poloha se doplní potom
- Fotka bez GPS se na mapě ukáže tam, kde jste podle historie v tu chvíli byli
- Když fotky polohu nemají, otevře se místo prázdné mapy mřížka
- Vybraná složka s fotkami zůstane vybraná, i když se procházení přeruší

## 1.0.1
- OneDrive: čas a poloha fotek se čtou přímo ze souborů, protože je OneDrive u osobních účtů často nevrací
- pCloud: opravené velké náhledy
- Když cloud náhled nemá, zmenší se originál, a když fotka nejde načíst, aplikace napíše proč
- Seznam fotek se mezi počítačem a telefonem přenáší s databází

## 1.0.0
- První veřejné vydání

## 0.1.1
- Opravené rozbalovací nabídky, které se na některých displejích kreslily špatně
- Složku pro databázi si vyberete přímo v cloudu, jde i založit novou
- Databáze může být i na vlastním serveru (WebDAV: Nextcloud, NAS)
- Synchronizace už databázi zbytečně nenahrává, když se nic nezměnilo

## 0.1.0
- První verze
