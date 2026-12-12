# Czech group B theory exam

## Sources

- [Act No. 247/2000 Coll., section 40](https://e-sbirka.gov.cz/sb/2000/247?odkazId=31080405&zalozka=text)
- [Decree No. 167/2002 Coll., section 17](https://e-sbirka.gov.cz/sb/2002/167/2016-03-14)
- [Ministry eTesty](https://etesty.md.gov.cz/ro/Home/)

The law sets a 30-minute test. The examiner doubles the time for applicants who document dyslexia or dysgraphia. A practice simulation can offer a 60-minute setting without requesting health information. The test has 25 questions, a maximum of 50 points and a passing score of 43. Incorrect and unanswered responses contribute zero.

| Category | Questions | Points each |
| --- | ---: | ---: |
| Pravidla provozu | 10 | 2 |
| Zásady bezpečné jízdy | 4 | 2 |
| Dopravní značky a signály | 3 | 1 |
| Řešení dopravních situací | 3 | 4 |
| Podmínky provozu vozidel | 2 | 1 |
| Související předpisy | 2 | 2 |
| Zdravotnická příprava | 1 | 1 |

Question types include three text choices, yes/no, and three image choices. Dynamic tasks may use a video or animation as the stimulus. See the [official introduction of 24 dynamic questions in 2025](https://md.gov.cz/getattachment/Dokumenty/Ministerstvo/Vestniky-dopravy/Vestniky-dopravy-2025/Vestnik-dopravy-9-2025/VD9-22-08-2025.pdf.aspx#page=4). The new [official practice test](https://etesty.md.gov.cz/et/etest/b) was observed with at least two video modes. One sample clip had automatic looping. A second clip required Play and permitted answer selection before playback. Confirm settings and controls for each dynamic type before implementing them.


## Practice engine in 2.0

See the [consolidated decree](https://www.zakonyprolidi.cz/cs/2002-167#p17) and [time limit](https://www.zakonyprolidi.cz/cs/2000-247#p40). The local engine applies the quotas above, including the 42/43 boundary. It rejects insufficient pools. It selects safe-driving questions from documented B entries and uses the active cross-group catalogue for the other topics. The currently substantiated B subset alone cannot fill the sign and traffic-situation quotas.

The user may opt into online dynamic items. They open on the official host. The local app controls answer selection and the timer. No exact video quota, native playback or equivalence to the official test is claimed. The UI labels every such attempt as orientation practice and links to the [official B test](https://etesty.md.gov.cz/et/etest/b).

A fixed deadline survives reloads. A monotonic reference, persisted time checkpoints and checks on visibility changes limit clock rollback. A detected backward jump over the tolerance expires the attempt. A device without a trusted clock cannot establish elapsed time while all tabs were closed if its clock was manipulated. Web Locks and state checks prevent duplicate completion on supported browsers. There is no certified anti-cheat protection. See [testing](TESTING.md).
