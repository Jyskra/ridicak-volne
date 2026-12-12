# Kontrola otázek k 12. 12. 2026

[Elektronický věstník](https://etesty.md.gov.cz/ro/Bulletin) uvádí [vydání z 8. 10. 2026](https://etesty.md.gov.cz/binary_content_storage/Vestnik/etesty_za_20261008_195641.pdf). Datum vydání se liší od poslední kontroly i od platnosti konkrétní otázky.

| Rozsah | Celkem | Bez videa | S videem | Chybí proti uvedenému zdroji | Nevyřešený rozpor v porovnaném obsahu |
| --- | ---: | ---: | ---: | ---: | ---: |
| Vydání PDF a seznam 99 | 1 136 | 934 | 202 | 0 | 0 |
| Aktivní kategorie a sjednocení devíti lekcí | 1 124 | 924 | 200 | 0 | 0 |
| Záznamy po platnosti v archivu | 12 | 10 | 2 | 0 | 0 |
| Doložený výběr B | 114 | 111 | 3 | 0 | 0 |
| Celá zkušební databáze B | neznámý | — | — | nelze určit | nelze určit |

Výběr B tvoří 101 položek [lekce bezpečné jízdy](https://etesty.md.gov.cz/ro/DLArea/Index?id=3) a 13 dalších přesných shod s [papírovým testem](https://etesty.md.gov.cz/ro/PrintPaperTests). Členství ve skupině B zůstává u 1 010 aktivních otázek neurčené. Jde o neznámý rozsah použitelnosti. Z této hodnoty nelze vypočítat počet chybějících otázek pro B. Nulový počet doložených otázek v tématu neznamená, že se téma u zkoušky nevyskytuje.

| Téma | Vydání | Aktivní | Z aktivních s videem | Doložené B |
| --- | ---: | ---: | ---: | ---: |
| Pravidla provozu | 444 | 441 | 29 | 8 |
| Zásady bezpečné jízdy | 157 | 154 | 5 | 101 |
| Značky a signály | 222 | 221 | 32 | 0 |
| Dopravní situace | 154 | 153 | 134 | 0 |
| Podmínky provozu | 45 | 45 | 0 | 2 |
| Související předpisy | 79 | 75 | 0 | 2 |
| První pomoc | 35 | 35 | 0 | 1 |

## Co přesně kontrola dokládá

1. Parser PDF oddělil pět ukázek v první kapitole, otázky v kapitolách 2 až 8 a klíč v kapitole 9. Porovnal všechny kódy, body a pozice správných odpovědí. Porovnání přesného textu a pořadí možností proběhlo proti [úplnému online seznamu](https://etesty.md.gov.cz/ro/Bulletin/List?id=99).
2. Přísná akvizice odmítla rozdíl seznamu 99 proti sedmi kategoriím 52 až 58. Sjednocení všech devíti lekcí souhlasí s kategoriemi včetně číselných identifikátorů. U všech 12 položek mimo lekce bylo navíc ověřeno znění, přiřazení a strukturovaná odpověď eTestů s `validTo` dne 12. 12. 2026 v 00.00. [Evidence](validity.json) obsahuje jednotlivé kódy, čísla záznamů, platnost a SHA-256 odpovědí a PDF. Příklad je [záznam 1742](https://etesty.md.gov.cz/api/v1/PublicWeb/Question/1742).
3. Zůstaly zachované soubory `catalogue.json` a `practice.json` včetně revizí. Aplikace aplikuje [omezení na nové sady](../web/assets/availability.mjs) a porovnává je v testech s evidencí. Uživatelé mají v katalogu dál celý archiv.
4. Sestavení ověřilo kontrolní součty 323 místních obrázků, všechny se podařilo dekódovat. Aktivní sada používá 322 různých obrázků. Při kontrole 202 odkazů na MP4 odpovědělo 201 na HEAD, poslední odpověděl na rozsah 128 bajtů s HTTP 206. To prokazuje dosažitelnost odkazů v době kontroly. Nové úplné dekódování všech videí ani oprávnění k jejich šíření tato kontrola nedokládá. Videím zůstaly pouze odkazy na eTesty.
5. [Dřívější kontroly](DATA_VERIFICATION.md) popisují porovnání strukturovaných záznamů, médií a důkazů B. Při této kontrole nebylo provedeno nové individuální stažení všech 1 136 strukturovaných záznamů. Změny podléhají [kontrole před vydáním](DATA_PIPELINE.md).
