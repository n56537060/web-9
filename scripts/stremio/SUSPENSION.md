# Pozastavení Videotéky

Stav drží jediný řádek tabulky `suspension` v D1 mimo repozitář a mimo jednotlivé Pages projekty. První hlášení vloží řádek atomicky s hlášením. Další hlášení ho nepřepisují. Mazání údajů hlášení nemění stav služby. Veřejný stav vrací jen identifikátor služby a příznak pozastavení. Formulář nezobrazuje obsah podání.

## Konfigurace

- Worker `videoteka-hlaseni` běží na https://videoteka-hlaseni.videoteka-2c27ef87.workers.dev a má hlavní modul report-worker.mjs a druhý modul report-page.mjs. GitHub ho nepublikuje ani nezapisuje do D1.
- D1 `videoteka-hlaseni` je připojená jako DB, schéma je reports.sql. Při změnách neměňte vazbu na jinou databázi.
- OPEN=yes povoluje příjem formuláře. Samotné vypnutí příjmu neuvolňuje zámek. SITE_KEY a TURNSTILE_SECRET patří k widgetu pro tuto doménu. ACCOUNT je ID účtu, PAGES_TOKEN je samostatný secret Pages Write. Zachovejte je při aktualizaci. Cron běží každou minutu. Po přijetí podnětu zkontrolujte všech pět adres.
- Token má přístup k Pages celého účtu, názvy projektů omezuje pevný seznam ve Workeru. Worker nevolá žádné API GitHubu.
- Formulář ukládá číslo ČSFD nebo hash SKTorrentu a kód důvodu, ID podání a čas. Odkaz ani volný text se neukládají. Po 90 dnech se hlášení smažou při hodinovém úklidu. Zámek zůstane.

## Kontrola

- Zkontrolujte `/status` samostatného Workeru a v konzoli D1 použijte `SELECT * FROM suspension;`.
- Hlášení jsou neveřejná. V konzoli D1 je vyhledejte podle čísla. Při zpracování považujte hodnoty za nedůvěryhodné. Nezapisujte kontakty do Actions, logů ani veřejných issues.
- U všech pěti produkčních projektů musí být při pozastavení aktivní nasazení s označením `videoteka-paused-<číslo hlášení>`. Sledujte chyby naplánované úlohy Workeru, zejména při neplatném tokenu nebo vyčerpání kvóty.
- Přesměrování nahrazuje aktuální produkční verze. Neodstraňuje historické adresy nasazení, dříve stažená data ani případné kopie v cache klientů.
- Samostatný projekt videoteka-catalog není součástí tohoto doplňku.

## Ruční obnovení

1. Posuďte všechna hlášení a případně vyřaďte závadné odkazy i ze zdroje budoucích sestavení. Ověřte, že žádné nouzové nasazení už neprobíhá.
2. V D1 ověřte číslo prvního hlášení a počet přijatých hlášení. Bezprostředně před obnovením ověřte, že mezitím nepřibylo další. Zámek uvolněte pouze v administraci D1 po schválení obnovení, například příkazem níže s konkrétním číslem a počtem. Při nulovém počtu změněných řádků zastavte a prověřte stav.

   ```sql
   DELETE FROM suspension WHERE singleton=1 AND report_id='VR-SEM-DOPLNTE-CISLO'
     AND (SELECT COUNT(*) FROM reports)= -1;
   ```

3. Ověřte `paused: false`, spusťte jednou nejnovější workflow stremio.yml z main s volbou deploy. Nespouštějte stará vydání. Ověřte všech pět produkčních adres a manifest. Během obnovy mohou být stránky ještě přesměrované.

## Údržba

Worker musí zůstat oddělený od publikačního workflow. Nevytvářejte novou databázi ani nemažte zámek při aktualizaci. Turnstile a token Pages Write patří pouze do šifrovaných secrets Workeru. Před nasazením ověřte minutový časovač, vazbu DB a adresu ORIGIN. V produkci nikdy netestujte odesláním platného hlášení.
