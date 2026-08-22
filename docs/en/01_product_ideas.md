# Deliverable 1 — Initial Product Ideas

| Field              | Detail                                                                   |
|--------------------|--------------------------------------------------------------------------|
| Author             | David Naranjo Ramírez                                                    |
| Programme          | MSc in Data Science & AI — Evolve Academy                                |
| Deliverable        | 1 — Initial product ideas                                                |
| Submitted document | [`docs/entregas/01_ideas_producto.md`](../entregas/01_ideas_producto.md) |
| Date               | August 2026                                                              |

> This is the English version of the coursework document submitted in Spanish. The Spanish file is the graded 
> deliverable; this version is provided for reference.

---

## Selection criteria

The three proposals in this document were filtered through four criteria, applied in this order:

1. **A real decision with an owner.** Each idea improves a specific decision currently made by an identifiable person inside an organisation, rather than producing a generic analysis with no recipient.
2. **Data as the core, not the decoration.** In all three, data collection, processing and cleaning are the main body of work and the principal source of technical difficulty.
3. **Data that exists, is public and is large.** No idea depends on obtaining private data or on simulating synthetic data in order to get started.
4. **It passes the ChatGPT test.** Each idea explicitly answers the question *"can a general-purpose assistant already do this?"*. Where the answer would be yes, the idea was discarded.

An appendix at the end lists the ideas that were considered and rejected, with the reasoning, to leave a trace of the ideation process.

*A note on the common thread: all three ideas sit within clinical research and pharmaceutical regulation. This is deliberate rather than a lack of variety. The author spent five years working operationally in that sector (clinical trial support for Pfizer, Medidata and Novo Nordisk; ICH GCP E6(R2) certified), which provides domain knowledge that is difficult to acquire from outside and allows the problem to be framed precisely before writing a single line of code.*

---

## Idea 1 — SiteForge: investigator site selection for clinical trials using public data

### The problem

**What happens today.** Before launching a clinical trial, the sponsor (or the CRO running it) must decide which hospitals and research centres will run the study, in which countries, and how many. That decision — site selection, or feasibility — is currently made by combining three unreliable inputs: feasibility questionnaires in which sites themselves estimate how many patients they expect to recruit, the sponsor's prior relationships with particular investigators, and the personal judgement of the clinical operations team. Site estimates are systematically optimistic and are almost never checked against their actual recruitment history.

**Why it is a problem.** Patient recruitment is the leading cause of clinical trial delay and one of the most frequent triggers of protocol amendments. Activating a site carries a high and largely irreversible fixed cost: contract negotiation, ethics committee approval, investigator training, shipment of supplies and medication, site initiation visit and ongoing monitoring. When an activated site ends up recruiting zero or one patient, that cost is lost in full and — more expensively — the study timeline slips. In a pivotal trial, each month of delay carries an opportunity cost far above the direct cost of the site itself.

**Which decision could improve with data.** Four linked decisions: which sites to include and which to drop; how to distribute them across countries; how many sites are needed to reach the target sample size within the planned window; and which inclusion/exclusion criteria should be revisited if the model anticipates insufficient recruitment. All four currently rely on expert judgement and could rely on verifiable historical evidence.

**Why this is not a technical exercise.** The decision exists, is taken several times a year by every sponsor, has a named owner (feasibility manager, study start-up manager, head of clinical operations) and has budget attached. A mature commercial market has been built specifically to address it, which confirms the pain is real and that someone pays to relieve it.

### Motivation

- **Social and economic relevance.** Shortening recruitment accelerates patient access to new treatments and reduces the cost of clinical development.
- **Professional interest.** Five years of experience inside the clinical trial ecosystem, with ICH GCP certification, allow far sharper hypotheses than a purely exploratory approach.
- **Technical interest.** The idea chains together most competencies of the programme: relational ingestion and modelling in PostgreSQL, entity resolution at scale, exploratory analysis, NLP over free-text fields, supervised learning with real labels, constrained combinatorial optimisation, visualisation and web deployment.
- **Data availability.** The AACT database (Aggregate Analysis of ClinicalTrials.gov), maintained by the Clinical Trials Transformation Initiative — a collaboration between the FDA and Duke University — is a free, public PostgreSQL database containing protocol and results information for every study registered on ClinicalTrials.gov. It holds over forty tables, spans more than twenty years, and is updated daily.

### Who it affects

- **Direct user:** feasibility, study start-up and clinical operations staff at small and mid-sized sponsors and CROs.
- **Organisations served:** clinical-stage biotechs without a competitive intelligence function, academic cooperative groups, hospital clinical trial units, biomedical research foundations and investigator-initiated trial sponsors — precisely the segment that cannot license the existing commercial platforms.
- **Indirect beneficiaries:** candidate patients, since better-informed site selection shortens time to treatment availability and reduces the number of trials cancelled for insufficient recruitment.
- **Secondary beneficiaries:** undervalued research sites. A small centre with an excellent track record in a specific indication but no prior relationship with the sponsor is invisible today; a system based on public history makes it visible.

### Why it has value

- **Better decisions.** Replaces a self-reported, optimistic estimate with verifiable historical evidence of each site's prior performance in the relevant indication.
- **Cost reduction.** Avoiding the activation of likely non-recruiting sites eliminates an entire fixed cost per correct call.
- **Risk detection.** Flags sites and countries with a history of studies terminated for slow recruitment, and protocols whose eligibility criteria are restrictive enough to anticipate recruitment problems.
- **Better planning.** Provides a recruitment curve forecast rather than assuming a uniform rate.
- **Transparency.** Every recommendation is accompanied by the specific NCT identifiers supporting it, so the user can verify the evidence in the public registry rather than trusting an opaque score.
- **Knowledge generation.** The underlying question — how much site-selection performance is achievable using open data alone — has no published answer and is interesting regardless of the result.

### Data feasibility (preliminary assessment)

High, and this is the strongest argument in favour of the idea. AACT supplies both the predictors and the target variable, with no synthetic data and no confidentiality agreements required. Site history is reconstructed from the facilities and locations tables; the target is derived from final study status, from the free-text field where sponsors explain why a study stopped, and from the comparison between anticipated and actual enrolment. Automatically classifying that free text to separate stoppages caused by insufficient recruitment from other causes is itself an NLP sub-problem with standalone value.

### Can ChatGPT already do this?

No — and the reason is the nature of the problem rather than the capability of the model. First, volume: a relational database of forty-plus tables and two decades of history does not fit into a conversation, not even in chunks. Second, the nature of the task: choosing the best combination of sites under budget, count and geographic constraints is combinatorial optimisation, not text generation; a general-purpose assistant selects greedily, site by site, which produces portfolios that are systematically worse than the joint optimum. Third, determinism: the same query repeated returns different rankings, which is unacceptable for a decision that must later be justified to a committee. Fourth, traceability: this system anchors every claim to verifiable public records, whereas an assistant may attribute to a site an experience that appears nowhere.

### Positioning against existing solutions

This market exists and is dominated by established players: Citeline (Sitetrove and Trialtrove, covering hundreds of thousands of investigators and sites, and since 2024 adding modules that apply machine learning and large language models to protocol design and investigator selection), IQVIA (site identification using real-world data and predictive modelling) and Medidata AI (feasibility analytics and enrolment forecasting).

Commercial products rely on proprietary, manually curated data behind expensive licences, and return recommendations the customer cannot audit or reproduce. This proposal is the open, reproducible alternative — same objectives, public data only, published methodology and metrics, and evidence the user can verify. The value is not in beating the incumbents but in quantifying how much of their performance is reachable without their data, and in serving the segment that will never license them.

### Acknowledged risks and limitations

- **No unique site identifier.** The same hospital appears under multiple spellings, abbreviations and languages. Normalising and deduplicating sites across twenty years and 170 countries is a non-trivial record linkage problem and will likely consume a substantial share of the effort. It is a risk, but also one of the strongest technical contributions of the work.
- **Registry bias.** ClinicalTrials.gov covers US trials and legally mandated registrations far more densely than European or academic studies, which limits generalisation and must be declared.
- **No patient-level data.** The registry contains no epidemiological or patient-volume information, which is precisely the advantage held by commercial vendors. The model predicts from observed historical behaviour, not from actual patient availability.
- **A moving regulatory context.** US legislation (FDORA) requires sponsors of certain pivotal studies to submit a diversity action plan with enrolment targets broken down by age, sex, race and ethnicity. However, the FDA implementation guidance remains in draft and the submission requirement will only take effect months after the final version is published. The demographic representativeness constraint will therefore be built into the optimiser as an optional, parameterised feature justified by scientific generalisability — not as an already-binding legal requirement.

---

## Idea 2 — SentinelaPV: detection and prioritisation of drug safety signals

### The problem

**What happens today.** Once a medicine is marketed, its safety is monitored through spontaneous reporting databases: healthcare professionals, patients and manufacturers report suspected adverse reactions to regulators. The US database — FAERS, currently being consolidated into the FDA's new AEMS platform — publishes quarterly files containing demographics, drugs, coded reactions and outcomes. Detecting a safety signal in that flow, meaning a drug–reaction association appearing at disproportionate frequency, requires loading the files into a relational database, cleaning them, applying disproportionality statistics and then subjecting the output to expert medical review.

**Why it is a problem.** The data is large and notably dirty. The same case may appear duplicated across successive reports; drug names are captured as free text mixing brand names, generics, combinations and misspellings across languages; dosage and date fields are irregular. Commercial signal detection suites are expensive and out of reach for small laboratories, generic manufacturers, pharmacovigilance consultancies and academic groups, which end up working with the public query dashboard or with spreadsheets.

**Which decision could improve with data.** Which drug–reaction associations to prioritise for medical review in the department's weekly or monthly cycle. This is a triage decision: the volume of candidate associations far exceeds human review capacity, so ordering the queue well is exactly where data adds value.

**Why this is not a technical exercise.** Pharmacovigilance is a legal obligation for every marketing authorisation holder, with a designated responsible person registered with the regulator. The process exists, is mandatory, consumes resources, and is currently addressed either with expensive tooling or manually.

### Motivation

- **Social relevance.** Early detection of a safety problem has direct, measurable public health impact — one of the few cases where a data project can argue a benefit in terms of harm avoided.
- **Professional and personal interest.** The author spent five years supporting pharmaceutical projects, including handling safety communications and medical emergency calls. That means knowing where the data comes from: how a report is taken, what is asked, which fields go unfilled and why the noise has the shape it has — a perspective uncommon among those analysing these databases from outside.
- **Technical interest.** The project is data-engineering intensive: downloading and versioning quarterly files, relational modelling, deduplication at scale, entity normalisation against standard vocabularies, disproportionality statistics, temporal analysis of signal evolution, and visualisation.
- **Data availability.** The FDA publishes quarterly files openly in ASCII and XML with history back to 2004, and provides a public API returning the same data as JSON.

### Who it affects

- **Direct user:** pharmacovigilance officers and analysts at small and mid-sized laboratories, generic manufacturers and specialist consultancies.
- **Organisations served:** academic drug safety research groups, hospital pharmacy services and regional pharmacovigilance centres.
- **Indirect beneficiaries:** patients and prescribers, through earlier risk detection.
- **Public-interest use:** health data journalism and patient associations, which currently lack an accessible tool to explore these databases with methodological rigour.

### Why it has value

- **Risk detection** is the central purpose of the system.
- **Task automation:** replaces a manual download, integration and calculation cycle repeated every quarter across many organisations.
- **Cost saving:** an open alternative to expensive commercial tooling for the segment that cannot access it.
- **Better decisions:** turns an unmanageable review queue into a prioritised list with explicit, reproducible statistical criteria.
- **Transparency:** publishing method and code lets a third party reproduce the exact result, which proprietary tools do not allow.

### Data feasibility (preliminary assessment)

High in availability and volume, with one important caveat to verify before committing: the reaction terms in the database are coded using a regulatory medical dictionary whose redistribution is subject to licensing. The project must be designed so that the analysis and the code are public without redistributing the dictionary itself.

### Can ChatGPT already do this?

No. Signal detection is a statistical computation over millions of records: it is a problem of aggregation and contrast over contingency tables, not of language. A general-purpose assistant cannot ingest the volume, cannot guarantee exhaustiveness of the calculation, and cannot deduplicate cases reproducibly. Moreover, the hardest and most outcome-determining part — normalising free-text drug names and removing duplicates — is data engineering work, not conversation.

### Acknowledged risks and limitations

- **Structural biases of spontaneous reporting.** Under-reporting is pervasive, and reporting rises artificially once a risk becomes public or newsworthy. There is also no denominator: the number of patients exposed to the drug is unknown, so incidence cannot be computed and causality cannot be established. The product must be presented explicitly as a hypothesis prioritisation system for human review, never as a detector of causal relationships. Miscommunicating this limitation would be the gravest possible error in this project.
- **Duplicates.** Duplicate case removal fully determines the validity of the statistics; it is the critical point of the pipeline.
- **A crowded academic field.** Substantial literature and several open-source packages already perform disproportionality analysis. The differentiating contribution must lie in the product and in the quality of the cleaning pipeline, not in the statistical method, which is well established.

---

## Idea 3 — LinguaSafe: multilingual auditing of medicinal product information

*This is the most original of the three ideas and the one least resembling anything on the market. It arises from an uncommon intersection of background: professional translation, the pharmaceutical industry and data science.*

### The problem

**What happens today.** Every medicine authorised through the EU centralised procedure publishes its product information — summary of product characteristics for professionals, labelling, and package leaflet for patients — in the twenty-four official EU languages plus Icelandic and Norwegian. These versions are not free translations: they must be faithful to the adopted English text and conform to a common template and to a repertoire of standard statements and terms that the European agency publishes in every language.
Linguistic review is carried out by member states and companies under very compressed timelines, and every subsequent variation to the medicine requires the full set of annexes to be retranslated and re-reviewed in all languages.

**Why it is a problem.** The process is manual, repetitive and performed under schedule pressure, on material where an error has clinical consequences: a mistranscribed dose, an omitted contraindication, an altered administration frequency or a softened warning in one particular language are all potential causes of medication error. On top of that, the package leaflet is subject to readability requirements and user testing, and there is evidence that many leaflets remain hard to understand for their intended audience.

**Which decision could improve with data.** Where to concentrate limited human review effort. Rather than reviewing twenty-six versions with equal intensity, the system flags which sections and which languages diverge from the original or deviate from standard terminology, and orders the review by risk. Again, a triage problem over a scarce
resource.

**Why this is not a technical exercise.** Linguistic review of product information is a mandatory step of the European regulatory procedure, with defined actors and deadlines, and a specialised language services industry that bills for performing it. The problem is not hypothetical: it is an existing industrial process.

### Motivation

- **A unique fit with the author's profile.** A degree in Translation and Interpreting, command of Spanish, English, French and Portuguese, five years in the pharmaceutical industry, and data science training. The three components of the problem — language, pharmaceutical regulation and data analysis — converge precisely at that point, making this project hard to replicate from any other background.
- **Social relevance.** The quality and comprehensibility of medicine information affects patient safety directly and unequally: a patient reading the leaflet in a less-scrutinised language depends entirely on the quality of that translation.
- **Technical interest.** The project is intensive in applied NLP: text extraction from structurally complex documents, section segmentation, parallel text alignment, multilingual vector representations to detect semantic divergence, deterministic numerical consistency checks, and language-specific readability metrics.
- **Data availability.** The European agency publishes product information for centrally authorised medicines in all official languages, along with templates and standard statements translated into each, and provides structured downloads about the medicines it evaluates. A widely used parallel corpus built from these same documents also exists in machine translation research and is useful as reference and evaluation material.

### Who it affects

- **Direct user:** regulatory affairs managers at marketing authorisation holders, quality leads at life-sciences translation providers, and linguistic reviewers at national medicines agencies.
- **Organisations served:** laboratories managing broad product portfolios with frequent updates, for whom the cumulative cost of multilingual review is significant; and medical localisation companies, which can use it as a pre-delivery quality control.
- **Indirect beneficiaries:** patients and healthcare professionals in countries whose language receives less scrutiny precisely those most exposed to an undetected translation error.
- **Research use:** groups in translation studies, medical terminology and health communication, which currently lack a systematic measurement of cross-language divergence in this corpus.

### Why it has value

- **Risk detection:** identifies discrepancies with potential clinical impact, with particular reliability on numerical checks, which are objective, automatable and critical.
- **Time saving:** concentrates human review where there are indications of a problem instead of spreading it uniformly across twenty-six versions.
- **Task automation:** replaces repetitive mechanical checks currently done by reading documents side by side.
- **Better end-user experience:** readability measurement by language and section allows the objectively hardest leaflets to be flagged and improved.
- **Knowledge generation:** systematically quantifying how much divergence exists between language versions of European product information is a question of independent academic interest with no published large-scale answer.

### Data feasibility (preliminary assessment)

High in availability: the corpus is public, large, multilingual and aligned by construction, since each language version corresponds to the same document and follows the same section template. The difficulty is not in obtaining the data but in processing it: extracting text from complex layouts across twenty-six languages is dirty, laborious work
and constitutes the real core of the engineering effort.

### Can ChatGPT already do this?

Partially — and that part is not the product. A general-purpose assistant compares two paragraphs pasted into a conversation perfectly well. What it cannot do is audit thousands of documents across twenty-six languages exhaustively, deterministically and reproducibly, guarantee that no figure was left unchecked, or produce the same result twice on the same input. In a regulated context, a finding that cannot be reproduced does not serve as quality control evidence. Furthermore, the most valuable component of the system — numeric consistency and standard terminology checking — is deterministic by design, precisely so that it does not depend on the variable judgement of a generative model.

### Acknowledged risks and limitations

- **Extraction quality.** Source documents have heterogeneous structures; faulty section segmentation would generate cascading false positives. Extraction should be validated before anything is built on top of it.
- **Validating findings.** Confirming that a detected divergence is genuinely an error requires competence in the language assessed. Mitigation: restrict qualitative validation to the languages the author commands (Spanish, English, French, Portuguese) and rely for the rest on objective checks — figures, units, presence or absence of sections and standard statements — that do not depend on linguistic judgement.
- **Scope creep.** Auditing twenty-six languages and every section from the outset is unfeasible. The minimum viable version should be limited to a subset of medicines and to the checks with the highest clinical impact.

---

## Comparison and assessment

| Criterion                   | SiteForge                     | SentinelaPV              | LinguaSafe                 |
|-----------------------------|-------------------------------|--------------------------|----------------------------|
| Clarity of the buyer        | High                          | High                     | Medium-high                |
| Data availability           | Very high                     | Very high                | High                       |
| Data engineering difficulty | High                          | Very high                | High                       |
| Methodological richness     | Very high (ML + optimisation) | Medium-high (statistics) | High (multilingual NLP)    |
| Originality vs. the market  | Low (mature market)           | Medium                   | High                       |
| Fit with the author's       | Very high                     | Very high                | Unique                     |
| profile                     |                               |                          |                            |
| Principal risk              | Site name normalisation       | Duplicates and dictionary| Extraction and multilingual|
|                             |                               | licensing                | validation                 |

### Recommendation for Deliverable 2

**First choice: SiteForge.** The best ratio of demonstrable value to controlled risk. The data source provides both predictors and a real target variable, enabling honest quantitative evaluation against simpler baselines. It chains the largest number of programme competencies and addresses an identifiable buyer. Its weakness — mature commercial competition — becomes a strength if the project is framed as a research question (how much performance is achievable with open data alone) rather than a claim of superiority.

**Strong alternative: LinguaSafe.** The most distinctive option and the one producing the least comparable portfolio piece. Recommended if originality and professional differentiation are prioritised over the strength of the predictive modelling component. Requires disciplined scope control from day one.

**Third choice: SentinelaPV.** Solid and socially relevant, but competing with the most prior literature and the most existing open-source tooling, and carrying an unresolved licensing question that should be settled before committing.

---

## Appendix — Ideas considered and rejected

| Idea considered                          | Reason for rejection                                                     |
|------------------------------------------|--------------------------------------------------------------------------|
| AI-powered personalised Chinese tutor    | Scope hard to contain and weak evaluation: without real users,           |
|                                          | personalisation can only be demonstrated on simulated data. Saturated    |
|                                          | market, and the data component would be secondary to content production. |
| Personalised intelligent tourist guide   | An existing application by the author could serve as a base, but data is |
|                                          | scarce and would have to be generated from scratch. The data science     |
|                                          | component would be subordinate to web development.                       |
| Generic team composition engine from CVs | Requires sensitive personal data that is not accessible, forcing the use |
|                                          | of synthetic CVs; the internal talent marketplace space is crowded; and  |
|                                          | AI systems applied to personnel selection are high-risk under European   |
|                                          | regulation, adding a compliance burden disproportionate to an academic   |
|                                          | project.                                                                 |
| Team composition engine verticalised to  | Retains the underlying problem: without real HR data, evaluation depends |
| clinical research                        | entirely on synthetic data generated by the author, which weakens        |
|                                          | credibility relative to the three selected ideas, all grounded in real   |
|                                          | public data.                                                             |

---

## Next steps towards Deliverable 2

- Run a technical probe of the preferred idea's data source before committing: connect, measure real volume, check the proportion of missing values in critical fields and assess how dirty the identifiers are.
- Verify licensing and usage terms for every source involved, especially controlled vocabularies and dictionaries.
- Define the minimum viable version and, above all, what is explicitly out of scope.
- Establish the evaluation protocol — metrics, baselines and success criteria — before building the model, not after.
