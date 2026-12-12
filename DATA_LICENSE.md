# Official data and media rights

The MIT licence covers original code in this repository. Official questions, answer options, imagery, videos and other source assets retain their respective rights.

The Ministry of Transport's [information response of 12 June 2026](https://md.gov.cz/Ministerstvo/Zadost-o-poskytnuti-informace-(1)/Poskytnute-informace/Testove-otazky-(1)) describes a protected question database, a division of authorship and rights involving the Ministry, the Association of Driving Schools of the Czech Republic (AAČR) and Palacký University Olomouc, and licensing for newer questions. According to the indexed response, the Ministry does not require separate consent or a licence agreement for use of the published question database and associated image materials. The response identifies O2 ITS as a hosting provider for multimedia on infrastructure rented by the Ministry.

Before release, retain the Ministry response as review evidence and confirm whether each video, animation and audio asset can be linked, embedded, rehosted and downloaded for offline use. The response about the published database and imagery does not by itself establish the scope of each of these uses. Unresolved required media block public release. Public source files remain linked to their provenance. Do not copy candidate materials into the public repository.

Official access starts at the [electronic bulletin](https://etesty.md.gov.cz/ro/Bulletin) and [eTesty](https://etesty.md.gov.cz/ro/Home/). The indexed Ministry response says there is no public question API and an individual paid export is possible. Any paid request requires maintainer authorization.

The [CK03000009 licence agreement in the Czech register of contracts](https://smlouvy.gov.cz/smlouva/31972736) describes the Ministry's rights to named project outcomes, including a pilot video-based question collection, and the Ministry's ability to grant a sublicense. Confirm asset-level coverage and retain evidence of any sublicense or other permission the project relies on.

The practice build bundles a curated set from the Ministry's public group B safe-driving lesson and text questions individually identified in an official group B paper sample. The exact edition and source are attached to the practice data. Each included record matches the bulletin and a separately fetched structured record. Included still images match the official URL, expected media type and published SHA-256, with a successful full image decode. The preview uses the published database and associated image materials on the basis described in the Ministry's information response. Video and audio redistribution remain outside the approved practice scope.

The public catalogue uses the same published question database and still-image basis across the bulletin’s categories. The catalogue keeps source links for records that require media or display controls beyond supported practice. Official video clips may be checked locally during the audit. They are linked through eTesty and omitted from the distributed assets.

The catalogue offers answer practice for decoded videos using the Ministry’s public playback links. The browser requests the selected clip directly from eTesty when the learner opens it. Answer keys in the catalogue are reconciled with the bulletin and the structured practice records.

## Czech road signs

The legal descriptions and illustrations in `web/data/signs.json` and `web/data/signs/` come directly from the annexes to [Decree 294/2015 Sb.](https://e-sbirka.gov.cz/sb/2015/294/2025-07-01), distributed through [e-Sbírka open data](https://opendata.eselpoint.cz/datove-sady-esbirka/). The basis for reuse of the enacted text and its annexes is the official-work exclusion in [section 3(a) of Act 121/2000 Sb.](https://e-sbirka.gov.cz/sb/2000/121#par_3). Each illustration retains the original download URL and SHA-256. The build removes blank margins, separates combined examples and stores lossless WebP. This basis does not extend to independently drawn artwork on third-party websites.

[City of Plzeň, SVSMP, Svislé DZ](https://opendata.plzen.eu/public/opendata/detail/6) supplies a local signal for ordering lessons. The public dataset page lists no explicit reuse licence. The repository contains only coarse derived count bands. No geometry, location records or source archive are redistributed. No OpenStreetMap data is bundled.

The lesson cues, examples and quiz logic are original project material under MIT. The optional links to existing official questions use IDs and revision hashes. No Ministry asset is copied into the sign catalogue. See [the review procedure](docs/SIGNS.md) for boundaries and reproducibility.
