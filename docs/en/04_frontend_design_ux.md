# Deliverable 4 — Front-end design and user experience

| Field | Detail |
|---|---|
| Author | David Naranjo Ramírez |
| Programme | MSc in Data Science & AI — Evolve Academy |
| Deliverable | 4 — Front-end design and user experience |
| Submitted document | [`docs/entregas/04_diseno_frontal_ux.md`](../entregas/04_diseno_frontal_ux.md) |
| Repository | github.com/dnarram/evolve-data-science-project.git |
| Date | December 2026 |
| Selected idea | SiteForge |
| Core decision | Given a protocol (indication and phase), which Spanish sites have demonstrable experience in similar trials, and which trials prove it |
| Result | A navigable mockup of five screens, generated with the product's templates and its real output |
| Data snapshot | 2026-12-09T10:00:05 (date processed by ClinicalTrials.gov) |

> This is the English version of the coursework document submitted in Spanish. The Spanish file is the graded deliverable; this version is provided for reference. The interface is in Spanish, so the images are the same captures and the text quotes its labels in translation.

This deliverable designs how the data of [Deliverable 2](02_data_and_preparation.md) and the model of [Deliverable 3](03_machine_learning.md) are used.

## 1. Usefulness and value of the product

**Who it is for.** Whoever prepares the site selection of an oncology clinical trial: the person responsible for feasibility, study start-up or clinical operations at a small or mid-sized sponsor, a mid-sized contract research organisation (CRO) or an academic group. They usually work without the commercial platforms that gather this information.

**Their task.** With a new protocol, that person must propose a list of candidate sites and defend it before their team. Today they start with the sites they already know and with questionnaires the sites themselves fill in. Checking in the public registry where a similar trial was run before is slow: each hospital is written in dozens of ways, and has to be searched name by name. This description comes from the author's experience in clinical-trial operations; no interviews or user tests have been done.

**What it solves.** SiteForge answers one question: given an oncology indication and, optionally, a phase, which Spanish sites have taken part in similar trials, and which trials those are.

**Essential functions of the MVP.**
- Search by indication and phase.
- See the sites with the trials that prove their experience, each linked to the registry.
- Open a site and check which names of the registry are attributed to it.
- Download the list.

**What they will be able to decide.** Which sites to send the feasibility questionnaire to first, and with what evidence to defend that shortlist: the trials themselves, which anyone can open in the registry. They will also see experienced sites they did not know. The product does not decide for them: experience is not performance, because the registry does not publish how many patients each site recruited.

## 2. User flow

**A use case.** A feasibility lead receives a protocol in non-small-cell lung cancer. She types "Carcinoma, Non-Small-Cell Lung", sees 264 sites, opens the first, reviews which names it gathers, discards a similar name that is another hospital, and downloads the list to send the first questionnaires.

There is a single path, with no account and no configuration:

1. **Enter.** They see the question the product answers, the search and the frequent indications (figure 1).
2. **Choose** an indication from the list that appears while typing and, optionally, a phase.
3. **Receive** the table of sites: how many trials prove each one's experience, in which years, and which (figure 2).
4. **Check.** They open a site to see those trials and the names it gathers (figure 3), or open a trial in ClinicalTrials.gov.
5. **Take away** the list as CSV, with every trial of each site, for their report.

```mermaid
flowchart LR
    A[Entrar] --> B[Elegir indicación y fase]
    A -. indicación frecuente .-> C
    B --> C[Tabla de centros]
    B -. término desconocido .-> B
    C -. sin resultados .-> B
    C --> D[Detalle de un centro]
    D -. volver .-> C
    C --> E[Ensayo en el registro]
    D --> E
    C --> F[Descargar CSV]
```

If the term does not exist or the filter leaves no result, the page says what to do (section 4). The address of each page will hold the search, so a result can be shared.

![Start screen](../entregas/img/04_inicio.png)

*Figure 1. Start, before searching.*

## 3. Front-end design

The mockup is not a drawing: the product's templates generate it from its real output, saved as [navigable pages](../mockup/index.html). It is a static mock: only the path of the example is linked, and the example was not chosen by the author but by a rule fixed beforehand: the indication that most trials carry as their own diagnosis, and the first site of its table.

![Main screen](../entregas/img/04_pantalla_principal.png)

*Figure 2. Main screen: sites with experience in "Carcinoma, Non-Small-Cell Lung". The first ten of 264 are shown.*

From top to bottom, the main screen holds:

- **The question and the search**: the indication, with suggestions while typing, and the phase.
- **Three cautions always visible**, each linked to its explanation, further down the page.
- **The summary.** The 264 sites appear in 279 of the 459 trials of the indication; the others have no site with an identifiable name. It warns that the order is not a ranking.
- **The table.** Each row is a site: its most frequent name in the registry, in how many ways it is written and its marks of uncertainty; the number of trials, with a bar; the start years, and the three most recent trials linked to the registry, with a link to the rest.
- **The foot**: the source and its date.

![Detail of a site](../entregas/img/04_detalle_de_centro.png)

*Figure 3. Detail, opened from the first row: the 170 ways of writing Vall d'Hebron, its 13 similar names not added, and the 127 trials of the indication searched. Across every indication it adds up to 828.*

The detail is where a row is checked: it lists every trial the row counts, with its title, phase, start year and status.

## 4. User experience

**The principle.** The user must be able to check what they see and know how far to trust it. So the evidence sits in the row itself and doubt is said in words. Each screen decision was taken against an alternative:

| Decision | Discarded alternative | Reason |
|---|---|---|
| Indication chosen among the registry's terms, with suggestions | Free text in Spanish | Without an exact match, it would look as if there were no sites when there are |
| One phase filter; by default, all | Several checkboxes | The usual question is one phase; "all" covers the rest |
| Results in a table | Cards or a map | Comparing figures needs columns; the registry gives the city, not the hospital's position |
| No rank column | A numbered ranking | The rank would be read as the site's quality, and the model does not give that precision |
| Three linked trials per row and a link to the rest | Evidence behind a click, or hundreds of identifiers | Checking is the product's argument, and the row must stay readable |
| Cautions always visible | A collapsible note | A caution nobody opens does not warn |
| A single chart: the bar of each row | A series by year | The data under-represent recent years; it would read as a decline |
| Uncertainty as a symbol and words | A coloured score, or hiding the doubtful ones | The score does not measure probability; colour alone excludes whoever cannot tell it apart; hiding removes evidence |
| The detail is a page of its own | An overlaid panel | The back button works, and two sites can be opened at once |
| Afterwards: download the list | Saved lists and accounts | The task ends in a report made elsewhere; a CSV goes into it without creating an account |

**Uncertain results.** A "site" is a group of names the model considers the same hospital, and it is wrong in two ways. Each has its signal:

- **△ May include another hospital.** Some of the site's names were joined with little confidence. 138 of the 921 sites carry it. It invites a review of the names; it is not a verdict. Measured on the training data it tells little apart: the precision of the joins is 0.987 inside flagged sites and 0.995 outside. In the example, five of the ten sites gather names of other hospitals; all five carry the mark, and so does a sixth that mixes nothing.
- **≈ Similar names not added.** The model finds them similar, but did not join them: 478 pairs of sites. Their trials are not added, so a site's figure may fall short: a single name similar to Vall d'Hebron has 36 trials of the indication. Of the training pairs of names behind these links, 79 of 81 were the same site. It fails too: among the 13 of Vall d'Hebron there are two names of Hospital Clínic de Barcelona and one of the General de Elche. That is why the user decides.

All ten rows of the example carry ≈, because they are the hospitals with most names; the number tells them apart. In addition, a generic name ("Facility 1") is marked with †, one with a person's title is not shown, and a trial withdrawn before recruiting is counted, but said.

**Errors.** An unknown term keeps what was typed, explains that the terms are in English and proposes the closest ones (figure 4). A search with no result says how many sites there are without the filter and offers to remove it (figure 5).

![Unknown indication](../entregas/img/04_indicacion_desconocida.png)

*Figure 4. Unknown term.*

![No result](../entregas/img/04_sin_resultados.png)

*Figure 5. No result with the phase filter.*

**Charts and controls.** The only chart is the bar of each row: it shows at a glance how much experience falls from one site to the next, and the number is always written. There are two controls, a field with suggestions and a list of phases, because the question has only two inputs.

**Clarity and ease of use.** The headline is the user's question and the answer is the table. There is a single typeface and two colours with a function: copper marks links and warnings; blue, the bar and the keyboard focus. The controls are the browser's own: they work from the keyboard and without JavaScript. An automated test checks that every text colour reaches AA contrast.

**Limits.**
- The indications are in English, and some of the registry's terms are not diagnoses ("Recurrence").
- Names are shown as the registry writes them, with its typos.
- Whether a withdrawn trial should count as experience is a pending decision.
- On narrow screens the table scrolls sideways.
- The design has not been tested with users.

## 5. Continuity towards the final MVP

**To be implemented for the final presentation.** The whole path of section 2, with the detail of any site and a page for service failures, served by a web application in a container. The application will use the same templates that generate the mockup, already covered by tests.

**Future improvements.** Searching for a site by its name; choosing which sites go into the download; Spanish synonyms of the indications; a table adapted to mobile, and tests with users.

**Connection with the data and the model.**

| What is seen | Where it comes from |
|---|---|
| Indications, trials, phases, dates and statuses | Tables of Deliverable 2 |
| Which names make up a site | The pair classifier of Deliverable 3, unchanged, and a new clustering of its links |
| Marks △ and ≈ | The classifier's scores: a join below 0.60 has little confidence |

**What changed since Deliverable 3.** That deliverable concluded that the whole system was not yet enough for the MVP: the clustering joined distinct hospitals in a chain and formed one "site" of 3,255 names, which a front end could not show. Without changing the classifier, four ways of forming the sites were compared and a rule chose another, using only the training labels. The rule was fixed already knowing the results of Deliverable 3, so it is not a pre-registration. Reviewed afterwards on the test data already seen, which is a post-evaluation analysis and not a second evaluation, it joins distinct hospitals far less (end-to-end precision of 0.857, against 0.050), but leaves unjoined half of the names of the same hospital (recall of 0.495, against 0.974). For the user, a figure may fall short: that is why the signal ≈ matters. The largest site now gathers 183 names.

---

- [Navigable mockup](../mockup/index.html): [results](../mockup/resultados.html), [detail](../mockup/centro.html) and [download](../mockup/preseleccion.csv) of the ten sites shown
- [The mockup's data record](../../reports/mockup_data.json)
- [Choice of the clustering](../../reports/clustering_selection.md) and [post-evaluation analysis](../../reports/er_post_evaluation.md)
- [Model card](../model_card.md)
- [Design decisions (ADR)](../plan/decisions.md): ADR-013 (scope and clustering) and ADR-018 (rules of the front end)
