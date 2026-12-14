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

> This is the English version of the coursework document submitted in Spanish. The Spanish file is the graded deliverable; this version is provided for reference. The interface is in Spanish, so the images are the same captures.

This deliverable designs how what was built in [Deliverable 2](02_data_and_preparation.md) (the data) and [Deliverable 3](03_machine_learning.md) (the model) is used.

## 1. Usefulness and value of the product

**Who it is for.** Whoever prepares the site selection of a clinical trial: the person responsible for feasibility, study start-up or clinical operations at a small or mid-sized sponsor, a mid-sized CRO or an academic group. These organisations have no access to the commercial site-intelligence platforms.

**Their task.** This description comes from the author's experience in clinical-trial operations; no interviews or user tests have been done. With a new protocol, that person must propose a list of candidate sites and defend it before their team. Today they start from the sites they already know and from questionnaires the sites themselves fill in. Checking in the public registry where a similar trial was run before is slow: each hospital is written in dozens of ways, and has to be searched name by name.

**What it solves.** SiteForge answers one question: given an indication and, optionally, a phase, which Spanish sites have taken part in similar trials, and which trials those are.

**Essential functions of the MVP.**
- Search by indication and phase.
- See the sites with the trials that prove their experience, each linked to the registry.
- Open a site and check which names of the registry are attributed to it.
- Download the list.

**What they will be able to decide.** Which sites to send the feasibility questionnaire to first, and with what evidence to defend that shortlist: the trials themselves, which anyone can open in the registry. They will also see experienced sites they did not know. The product does not decide for the user: experience is not performance, because the registry does not publish how many patients each site recruited.

## 2. User flow

A single path, with no account and no configuration:

1. **Enter.** They see the question, the search and the most frequent indications (figure 1).
2. **Choose** an indication from the list that appears while typing and, optionally, a phase.
3. **Receive** the table of sites: how many trials prove each one's experience, over what period, and which they are (figure 2).
4. **Check.** They open a site to see its spellings and its trials (figure 3), or open a trial in ClinicalTrials.gov.
5. **Take away** the list as CSV, with every trial of each site, for their feasibility report.

```mermaid
flowchart LR
    A[Entrar] --> B[Elegir indicación y fase]
    B --> C[Tabla de centros]
    B -. término desconocido o sin resultados .-> B
    C --> D[Detalle de un centro]
    C --> E[Ensayo en el registro]
    D --> E
    C --> F[Descargar CSV]
```

If the term does not exist or the filter leaves no result, the page says what to do and the user stays at step 2. The address of each page will hold the search, so a result can be shared with a link.

![Start screen](../entregas/img/04_inicio.png)

*Figure 1. Start: the question, the search, the three cautions and the frequent indications.*

## 3. Front-end design

The mockup is not a drawing: it is the product's templates fed with its real output and saved as [navigable pages](../mockup/index.html). The examples were not chosen by the author, but by a rule fixed beforehand: the indication that most trials of the cohort carry as their own, and the first site of its table.

![Main screen](../entregas/img/04_pantalla_principal.png)

*Figure 2. Main screen: sites with experience in "Carcinoma, Non-Small-Cell Lung". The first ten of 264 are shown.*

From top to bottom, the main screen holds:

- **The question and the search.** The indication, with suggestions while typing, and the phase.
- **Three cautions always visible**, each linked to its full explanation at the foot.
- **The summary**: 264 sites, 279 trials, and the notice that the order is not a ranking.
- **The table.** Each row is a site: its most frequent name in the registry, its spellings and its marks of uncertainty; the number of trials, with a bar; the period, and the three most recent trials linked to the registry, with how many more there are.
- **The foot**: the source, its date and the model's version.

**Data and model on screen.** The trials, the phases and the dates come from the tables of Deliverable 2. Which names make up a site is a result of the model of Deliverable 3; the marks △ and ≈ are its uncertainty (section 4).

![Detail of a site](../entregas/img/04_detalle_de_centro.png)

*Figure 3. Detail: the 170 spellings attributed to Vall d'Hebron (the 20 most frequent are shown), its 13 possible unmerged variants and its 828 trials across every indication; 127 are of the indication searched.*

## 4. User experience

**The principle.** The user must be able to check what they see and know how far to trust it. So the evidence sits in the row itself and doubt is said in words. Each screen decision was taken against an alternative:

| Decision | Discarded alternative | Reason |
|---|---|---|
| Indication chosen among the registry's MeSH terms, with suggestions | Free text in Spanish | There is no table of synonyms; matches would be invented |
| One phase filter; by default, all | Several checkboxes | A phase 1/2 trial counts in both; more states for no benefit |
| Results in a table | Cards or a map | Comparing figures needs columns; the registry's coordinates are municipal centroids |
| No rank column | A numbered ranking | It would claim a precision the model does not have |
| Three linked trials per row and "N more" | Evidence behind a click, or every identifier | Checking is the product's argument; hundreds of identifiers are not read |
| Cautions always visible | A collapsible note | A caution nobody opens does not warn |
| A single chart: the bar of each row | A series by year | The cohort under-represents recent years; it would read as a decline |
| Uncertainty as a symbol and words | A coloured confidence score, or hiding the doubtful ones | The score is not calibrated; colour alone excludes readers; hiding removes evidence |
| The detail is a page of its own | An overlaid panel | A page has an address that can be shared |
| Afterwards: open the trial and download | Saved lists and accounts | They need storage and identity, outside the MVP |

**Uncertain results.** A "site" is a group of names the model considers the same hospital, and it can be wrong in two ways. Each has its signal:

- **△ Possible mixture of sites.** The site gathers names joined only by weak links, with a score below 0.60. 138 of the 921 sites carry it. Measured on the training set, it separates little: the precision of the joined pairs is 0.987 inside flagged sites and 0.995 outside. In the example, the author read the spellings of the ten sites: five gather names of other hospitals, and all five carry the mark. That is ten rows, not a measurement.
- **≈ Possible unmerged variants.** Names the model believes belong to the same hospital but did not join: 478 pairs of sites. On the training set, 79 of 81 truly were. Their trials are never added to the site's; the user decides. It fails too: among the 13 variants of Vall d'Hebron it proposes Hospital Clínic de Barcelona.

In addition, a generic label that names no site ("Facility 1") is marked with †, and a name that contains a personal title is not shown.

**Errors.** An unknown term keeps what was typed, explains that the terms are in English and proposes those that contain it (figure 4). A search with no result says how many sites there are without the filter and offers to remove it (figure 5).

![Unknown indication](../entregas/img/04_indicacion_desconocida.png)

*Figure 4. Unknown term: the message, beside the field, says what to do.*

![No result](../entregas/img/04_sin_resultados.png)

*Figure 5. No result: the page offers the same search without the phase filter.*

**Charts and controls.** The only chart is the bar of each row: it shows at a glance how much experience falls from one site to the next, and the number is always written. There are two controls, a field with suggestions and a list of phases, because the question has only two inputs.

**Clarity and ease of use.** The headline is the user's question and the answer is the table; nothing else competes with them. There is a single typeface and two colours with a function: copper underlines what can be followed and blue draws the bar. The controls are native and the page can be walked with the keyboard, with no JavaScript. An automated test computes that every text colour reaches AA contrast. No signal depends on colour alone.

**Limits.** The indications are in English, as the registry publishes them. The design has not been tested with users. On narrow screens, the table scrolls sideways.

## 5. Continuity towards the final MVP

**To be implemented for the final presentation.** The whole path of section 2: search, table, detail of any site, error states and download, served by a FastAPI application in a container. The design will not have to be redone: the application will serve the same views and templates that generate the mockup (`src/siteforge/api/`), already covered by tests.

**Future improvements.** Searching for a site by its name; comparing two names with the model from the interface; Spanish synonyms of the indications; a second language; a table adapted to mobile, and tests with users. The map and recruitment prediction stay out of scope.

**Connection with the data and the model.**

| What is seen | Where it comes from |
|---|---|
| Indications, trials, phases and dates | Tables of Deliverable 2 |
| Which names make up a site | Pair classifier of Deliverable 3 and the clustering that joins its links |
| Marks △ and ≈ | Scores of the classifier, read with its strict threshold |
| "70.6 % of the rows carry an identifiable name" | Data manifest |

**What changed since Deliverable 3.** That deliverable concluded that the system was not usable: the clustering chained hospitals, with an end-to-end precision of 0.050 and one "site" of 3,255 spellings. A front end could not show that. Without touching the classifier, four ways of forming the sites were compared using only the training set, and a rule chose average linkage. That rule was fixed already knowing the results of Deliverable 3, so it is not a pre-registration. On the test set already seen, which is a post-evaluation analysis and not a second evaluation, the new clustering reaches a precision of 0.857 and a recall of 0.495: it no longer chains, but it splits hospitals. That is why the signal ≈ exists. The largest site now gathers 183 spellings.

---

- [Navigable mockup](../mockup/index.html): [results](../mockup/resultados.html), [detail](../mockup/centro.html) and [download](../mockup/preseleccion.csv)
- [The mockup's data record](../../reports/mockup_data.json)
- [Choice of the clustering](../../reports/clustering_selection.md) and [post-evaluation analysis](../../reports/er_post_evaluation.md)
- [Example of an experience profile](../../reports/experience_profile.md) and [model card](../model_card.md)
- [Design decisions (ADR)](../plan/decisions.md): ADR-013 (scope and clustering) and ADR-018 (rules of the front end)
