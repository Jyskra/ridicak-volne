# Kontrola před vydáním

## Aplikace 2.0

- [x] Ověřena shoda obsahu schválených dat s výchozí větví a oddělení nových sad od archivu. Viz [audit](CATALOGUE_AUDIT.md).
- [x] Lokální sestavení, regresní testy, pět šířek, velký text, ovládání klávesnicí, automatické kontroly přístupnosti a obě témata. Viz [výsledky a limity](TESTING.md).
- [x] Otestovány staré uložené relace, záloha, souběh karet, nedostupnost serveru, čekající aktualizace a chybné vstupy.
- [ ] Zkontrolovat finální CI a preview, otestovat instalaci a čtečky na fyzických zařízeních.
- [ ] Ověřit podklady k použití dat i offline obrázků podle [podmínek](../DATA_LICENSE.md). Videa ponechat jako externí odkazy.
- [ ] Před vydáním ověřit aktuální platnost a schválit změny ve větvi. Schválení aplikace se nevztahuje na jinou revizi dat.

## Úplná simulace B

- [ ] Obstarat autoritativní seznam všech aktivních kódů B. Znovu zkontrolovat příslušnost, text, pořadí, klíče, body a média.
- [ ] Ověřit chování všech dynamických úloh včetně opakování a času, povolené způsoby jejich použití a distribuce. Vyžádat nezávislou odbornou kontrolu.
- [ ] Ověřit přechod na nové vydání i návrat k minulému na kopii uživatelských dat. Offline zařízení převezmou změnu až po připojení a aktivaci aktualizace.

Do splnění těchto podmínek má časovaná sada zůstat výslovně orientační. Podpora dalších skupin vyžaduje jejich vlastní důkazy.

## Provoz repozitáře

Doporučená ochrana `main` zahrnuje povinnou kontrolu PR, zrušení zastaralých schválení po změně, povinné CI a zákaz přepisu historie. Nastavení ochrany větví se v této změně neupravuje. První běh plánované kontroly po přijetí na výchozí větev ověří oprávnění Actions. Postup schválení a návratu popisuje [datová pipeline](DATA_PIPELINE.md).
