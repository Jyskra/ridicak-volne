# Architektura verze 2.0

Statická PWA pro Cloudflare Pages. Sestavení `node scripts/build.mjs` vytváří `dist`. Aplikace běží bez backendu a bez externích skriptů. Používá moduly ES, lokální písma a ikony. Licence jsou vedle souborů v `web/assets`. Hlavičky v `web/_headers` omezují zdroje, vkládání do rámců, oprávnění a odesílání formulářů.

## Hranice modulů

- `model.mjs` ověřuje katalog, kompatibilní verze, otázky, relace a historii. Kód identifikuje otázku, revize určuje použitelnost dřívějšího výsledku.
- `study.mjs` sjednocuje běžné a dynamické otázky. `availability.mjs` omezuje nové sady a jmenovatele pokroku na aktivní rozsah. Archiv a jeho index zůstávají dostupné pro starší relace. Historie obsahuje i původní pokusy.
- `exam.mjs` odděluje výběr přípustných položek od kvót, bodování a hodin. Chybějící kategorie zabrání sestavení testu. Před přidáním další skupiny je nutné doložit její úplný rozsah, pravidla a podmínky médií.
- `views.mjs` vykresluje české obrazovky. `app.mjs` obsluhuje navigaci, události, časovač a práci offline. Text vkládaný do HTML se escapuje, zdrojové adresy a obrázky kontroluje model. Vizuální systém v `app.css` má dvě témata a respektuje omezení pohybu.
- `storage.mjs` načítá původní klíč `ridicak-volne-preview-v1`. Přidává výchozí hodnoty chybějících polí, zachovává kompatibilní rozpracované pokusy a odmítá poškozená data. Každý zápis nahrazuje jediný dokument v localStorage. Web Locks serializují změny po novém čtení a události storage přenášejí změny mezi kartami. Bez podpory zámků lze při souběhu přijít o poslední změnu. Záloha `ridicak-volne/2` vynechává živou relaci. Budoucí synchronizace by potřebovala samostatné řešení konfliktů a souhlas uživatele.

## Učení a statistiky

Chyba znamená okamžité opakování. Správné vybavení v termínu prodlužuje interval na 1, 3, 7, 14, 30 a 60 dní. Předčasné úspěchy úroveň nezvyšují. Zvládnutí vyžaduje alespoň třetí úroveň a neprošlý termín. Při dostatku nových i splatných otázek je každá třetí vybraná položka nová. Zbytek doplní nejdříve splatné položky. Den se určuje lokálně, týden začíná pondělím. Cíle započítávají odpovědi z dokončených sad.

Ukazatel připravenosti se objeví po prvním dokončeném orientačním testu a první zodpovězené otázce. Každá složka má váhu 25 %. Počítá se podíl probraných v aktivní sadě, podíl správných před termínem opakování v aktivní sadě, průměr podílů zvládnutých v sedmi tématech a průměr bodů z posledních nejvýše pěti zkoušek dělený 50. Ukazatel není pravděpodobnost úspěchu.

## Aktualizace a offline

Build ověří hash katalogu a obrázků a vytvoří cestu podle obsahu vydání. Worker načte aplikaci, data a obrázky doložené sady B. Další obrázky se ukládají při použití nebo hromadně z nastavení. Videa se neukládají. Nový worker čeká na zavření původních karet a přebírá použitelné obrázky podle hashe. Aktivace odstraní staré cache aplikace. Nekompatibilní změna otázek vyžaduje samostatnou migraci, jinak nelze slíbit pokračování starého pokusu.
