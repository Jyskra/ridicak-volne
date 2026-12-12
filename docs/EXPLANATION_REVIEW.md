# Ověřování vysvětlení

Znění, možnosti a klíč projdi v aktuálních eTestech podle kódu otázky. U každé možnosti porovnej navržené vysvětlení s příslušným pravidlem. U obrazové nebo video otázky otevři skutečné médium a ověř přímo v něm každý zmíněný detail. Při nejasném výkladu nebo nedostupném médiu vynech dotčenou vysvětlivku.

Až vysvětlení nezávisle zkontroluje a schválí správce, přidej záznam do `web/assets/explanations.mjs` pod oficiální kód. Zapiš `verified: true`, `reviewedBy`, `reviewedOn` ve formátu RRRR-MM-DD a `evidence` vytvořenou funkcí `explanationEvidence` z ověřené verze otázky. Do popisu kontroly uveď odkaz na konkrétní otázku v eTestech, pravidlo a ověřené médium.

- `byChoice` obsahuje záznamy podle ID chybné odpovědi. Každý má `why` pro konkrétní omyl, `tip` pro rozhodující pravidlo nebo viditelný detail a `sourceUrl` s odkazem na podklad.
- `general` je nepovinné vysvětlení správné odpovědi s poli `text` a `sourceUrl`. Starší pole `question.explanation` s těmito údaji funguje po doplnění stejného záznamu o ruční kontrole a hodnoty `evidence`.

Hodnota `evidence` váže vysvětlení na kód, revizi, zadání, správné ID, znění všech možností a média. Při rozporu se vysvětlení skryje. Pro novou verzi otázky nejdřív zopakuj kontrolu a pak ulož novou hodnotu.

## Pravidla pro opakované použití

`compileRules(approvedRules, ds.byId)` přijímá zkontrolované pravidlo s poli `id`, `verified`, `reviewedBy`, `reviewedOn`, `why`, `tip`, `sourceUrl` a `bindings`. Jedno pravidlo se hodí pro více otázek jen při shodě konkrétního omylu i rozhodujícího vodítka. Každá vazba obsahuje přesný kód `id`, ID nesprávné možnosti `choice` a otisk `evidence`. U obrázků a videí připoj `visualEvidence` se záznamem ověření konkrétního detailu. Neshoda otisku nebo absence vizuálního dokladu zabrání zařazení vazby. Konfliktní schválení se odmítají.

Automatizovat lze vyhledávání návrhů, tvorbu otisků a kontrolu změn. Správce kontroluje pravidlo a seznam vazeb společně. Shodné klíčové slovo ani název tématu nejsou dostatečným podkladem. Při změně právního podkladu znovu projdi všechny vazby daného pravidla.

Verze 2.0 nepřidává žádný schválený výklad. Nastavení se zobrazí po přidání prvního použitelného záznamu. Zkouška před odevzdáním vysvětlení nikdy nezobrazuje.
