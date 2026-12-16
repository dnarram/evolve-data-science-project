<div class="cover" markdown="1">

# SiteForge: clinical trial sites with demonstrable experience, from the public registry ClinicalTrials.gov

**Master's thesis**

MSc in Data Science and Artificial Intelligence — Evolve Academy

**Author:** David Naranjo Ramírez

December 2026

Repository: <https://github.com/dnarram/evolve-data-science-project>

</div>

> This is the English version of the thesis written in Spanish. [The Spanish text](../entregas/06_trabajo_fin_de_master.md) is the thesis itself. The Spanish file is the graded deliverable; this version is provided for reference. The product's interface is in Spanish, so the screenshots are the same.

## Abstract

Before a clinical trial starts, someone has to decide in which hospitals it will run. In a small sponsor or an academic group, that list usually starts from the sites already known and from questionnaires the sites fill in themselves. The public registry ClinicalTrials.gov says where each trial ran, but it does not identify hospitals: each sponsor writes the name its own way, and one site appears under dozens of spellings.

This thesis builds SiteForge, a product that answers one question: given an oncology indication and, optionally, a phase, which Spanish sites have taken part in similar trials, and which trials prove it. On a cohort of 3,185 trials, a classifier of pairs of names, trained on names labelled from an assisted proposal that the author reviewed and accepted, decides which spellings refer to the same site, and an average-linkage clustering forms the sites.

The classifier was evaluated once, on sites it had not seen. Its F1 was 0.723, against 0.628 for the best untrained baseline, and it beat that baseline in the strata of infrequent names with intervals that exclude zero. The whole system, however, failed in its first version: the clustering chained different hospitals together, with an end-to-end precision of 0.050. A second clustering, chosen by a written rule and with the training labels alone, reaches a precision of 0.857 and a recall of 0.495 on test data already seen; these figures have wide intervals, and are presented as a post-evaluation analysis and not as an evaluation. The product resolves 2,810 names into 921 sites and flags its uncertainty on every row.

The result is a web application in a container, reproducible from the repository: every figure comes from a versioned file, and every step is compared with it. The thesis also documents what it does not achieve: it measures experience, not performance; it has a single annotator; and nobody has used the product yet.

**Keywords:** clinical trials, site selection, entity resolution, record linkage, ClinicalTrials.gov, MLOps, reproducibility.

## Resumen

Antes de empezar un ensayo clínico hay que decidir en qué hospitales se hará. Quien prepara esa lista en un promotor pequeño o en un grupo académico suele partir de los centros que ya conoce y de cuestionarios que rellenan los propios centros. El registro público ClinicalTrials.gov dice dónde se hizo cada ensayo, pero no identifica los hospitales: cada promotor escribe el nombre a su manera, y un mismo centro aparece con decenas de grafías.

Este trabajo construye SiteForge, un producto que responde a una pregunta: dada una indicación oncológica y, si se quiere, una fase, qué centros españoles han participado en ensayos parecidos y qué ensayos lo acreditan. Sobre una cohorte de 3.185 ensayos, un clasificador de pares de nombres, entrenado con nombres etiquetados a partir de una propuesta asistida que el autor revisó y aceptó, decide qué grafías designan el mismo centro, y una agrupación por enlace promedio forma los centros.

El clasificador se evaluó una sola vez sobre centros que no había visto. Su F1 fue de 0,723, frente a 0,628 de la mejor línea base sin entrenamiento, y la superó en los estratos de nombres poco frecuentes con intervalos que excluyen el cero. El sistema completo, en cambio, falló en su primera versión: la agrupación encadenaba hospitales distintos, con una precisión de extremo a extremo de 0,050. Una segunda agrupación, elegida con una regla escrita y solo con las etiquetas de entrenamiento, alcanza una precisión de 0,857 y una exhaustividad de 0,495 sobre los datos de prueba ya vistos; son cifras con intervalos anchos, que se presentan como análisis posterior y no como evaluación. El producto resuelve 2.810 nombres en 921 centros y señala su incertidumbre en cada fila.

El resultado es una aplicación web en un contenedor, reproducible desde el repositorio: cada cifra procede de un fichero versionado y cada paso se compara con él. El trabajo documenta también lo que no consigue: mide experiencia, no rendimiento; tiene un solo anotador; y nadie ha usado todavía el producto.

**Palabras clave:** ensayos clínicos, selección de centros, resolución de entidades, enlace de registros, ClinicalTrials.gov, MLOps, reproducibilidad.

## Contents

1. [Introduction](#1-introduction)
2. [Background and related work](#2-background-and-related-work)
3. [Data](#3-data)
4. [Method: identifying the sites](#4-method-identifying-the-sites)
5. [Evaluation and results](#5-evaluation-and-results)
6. [The product](#6-the-product)
7. [Engineering and MLOps](#7-engineering-and-mlops)
8. [Discussion](#8-discussion)
9. [Conclusions and future work](#9-conclusions-and-future-work)
10. [References](#references)
11. [Appendices](#appendices)

## 1. Introduction

### 1.1 The problem

A clinical trial runs in hospitals, and choosing them is one of the first decisions of its start-up. Activating a site has a fixed cost: the contract, the ethics committee's approval, the team's training, the shipment of the medication and the initiation visit. If the site does not recruit, that cost is lost and the study's calendar slips. It is not a rare case: in a study of nearly 16,000 sites in 151 trials, one in ten enrolled no patient at all (Getz, 2012).

Whoever prepares that selection, the person in charge of feasibility or of study start-up, begins from two sources. One is the sites their organization already knows. The other is the feasibility questionnaires, in which each site estimates how many patients it will be able to enrol. This description comes from the experience of the author, who has worked in clinical trial operations; no interviews or tests with users were made for this work.

There is a third source, public and free: the registry ClinicalTrials.gov, where each trial declares the sites where it runs. With it one could check in which hospitals a similar trial has run before. In practice it is slow, because the registry has no site identifier. Each sponsor writes the name its own way, and the same hospital appears as "Hospital Universitari Vall d'Hebron", "Hosp Univ Vall D Hebron" or "Vall d'Hebron Institute of Oncology". Unless those spellings are joined, a hospital's experience is spread among them and looks smaller than it is.

### 1.2 The question and the scope

The work began with a larger scope: predicting each site's recruitment, classifying the reasons why trials stop, and optimizing a portfolio of sites. The review of the initial proposal asked for a single decision as the product's core, demonstrated in a solid and measurable way and with a relevant data component; the professor later added that he preferred a component trained on labels. The scope was then reduced to one question:

> Given a protocol, that is, an indication and a phase, which Spanish sites have demonstrable experience in similar trials, and which trials prove it?

That decision was written when the extraction of the data already existed, and before the tables were prepared, before any name was annotated, and before the model and the product were built.

Two facts about the data support the cut. The registry publishes recruitment per trial, not per site, so a site's performance cannot be measured with it. And the real obstacle, identifying the sites, is a data problem whose labels can be made by hand and whose result can be measured.

Left out, as future work, are the prediction of recruitment, the classification of stopped trials and the optimization of the portfolio. The cohort is limited to one area, oncology, and one country, Spain, so that one person can check the sites' identity by hand.

### 1.3 Objectives

The general objective is to build a minimum viable product that answers that question with public data, and to show with measurements how far it answers it well. It is made concrete in five objectives:

1. **Data.** Extract a reproducible cohort from the registry and prepare the tables the question needs, without requesting any personal data.
2. **Model.** Train a classifier that decides whether two of the registry's names refer to the same site, and evaluate it once, on unseen sites, against untrained baselines and with a success criterion fixed beforehand.
3. **System.** Turn the decisions about pairs into sites, and measure the result end to end.
4. **Product.** Design and build an application that shows the sites with the evidence behind each figure and with its uncertainty.
5. **Engineering.** Leave everything reproducible: each figure, in a versioned file; each step, compared with that file; and the product, packaged and with automated tests.

Chapter 9 returns to the five and says how far each is met.

### 1.4 Contributions

- A cohort of 3,185 trials with their 21,511 site rows, extracted from the official API and pinned by a fingerprint of its content.
- An annotation of 476 site names, stratified by frequency, made from an assisted proposal, with a note for each name, that the author reviewed and accepted, with its split by site between training and test.
- A pair classifier that beats the informative baselines in a single evaluation, with intervals computed by resampling sites.
- The measurement of a failure and of its correction: a clustering that chained hospitals together, and a second one, chosen by a written rule, that does not.
- A web application, with an API, that flags its uncertainty and builds itself from the repository.
- A working method, described in section 1.5, in which decision rules are written before measuring and the figures of the documents are checked automatically against the files they come from.

### 1.5 Working method

The project was organized in short phases, each with a document that fixes its tasks, its closed decisions and its acceptance criteria, stated as commands that can be run. Design decisions were written in a decision log, with their date, their reason and their amendments; when a decision changed, it was amended in writing before the code changed.

Three rules governed the work with data and models:

- **The rule before the measurement.** The success criterion, the rule for choosing the model and the rule for choosing the clustering were written before computing what they had to decide.
- **Results are not overwritten.** Each selection, training or evaluation is kept in a versioned file. A later run compares what it computes with that file and stops if it differs; only a later version may write it again, in a change of its own that says why.
- **The test set tunes nothing.** It was evaluated once, and what was computed on it afterwards is kept apart and labelled as post-evaluation analysis.

Appendix D summarizes the calendar, the technologies chosen and their reasons.

### 1.6 Structure of the document

Chapter 2 places the problem and reviews the work it rests on. Chapter 3 describes the data. Chapter 4 specifies the method for identifying the sites, and chapter 5 its evaluation and its results. Chapter 6 presents the product, and chapter 7 the engineering that makes it reproducible. Chapter 8 discusses the results, their limits and their validity. Chapter 9 gathers the conclusions and the future work. Appendix C is a glossary with the terms and the acronyms.

## 2. Background and related work

### 2.1 Site selection

Site selection is part of a trial's feasibility study. The CTTI initiative proposes planning recruitment from the design of the protocol, and treats feasibility and site selection as one of its three areas, with trial design and communication (Huang et al., 2018). The performance data the industry handles confirm that the choice matters, as the figure from Getz (2012) quoted in the introduction shows.

This work does not measure that performance. The public registry does not publish it per site, and a tool that pretended to would mislead its user. What the registry does offer is experience: in which trials a site has taken part. It is a weaker signal, but one that can be checked, and it is the one proposed as the starting point of the shortlist.

There are commercial platforms that gather information about sites for the sponsors who can pay for them. As far as the author could check, they publish neither their method for identifying sites nor an evaluation of its errors, so they do not serve as a measurable reference. The product of this work is aimed at those who have no access to them.

### 2.2 The registry and other sources

ClinicalTrials.gov is the registry of clinical studies of the U.S. National Library of Medicine. Zarin et al. (2011) describe its results database and warn that its usefulness depends on those who register the studies providing accurate and informative data. That warning applies to the site names, which are free text.

The AACT database is a relational copy of the registry, created to ease its aggregate analysis (Tasneem et al., 2012). There are also European registries and a Spanish one. This work uses ClinicalTrials.gov alone, for its open and documented API; it has not assessed the others as a source, and combining them is a natural extension.

Another way to identify sites would be to link each name to a catalogue that already assigns identifiers to organizations. It was set aside as the main method for two reasons. The official catalogue of Spanish hospitals lists only hospitals with beds, not the research institutes that appear in the registry. And linking free text to a catalogue is, again, an entity resolution problem, with the same need for labels to measure it.

### 2.3 Entity resolution

Deciding which records of a database refer to the same entity is known as record linkage or entity resolution. Its classic formulation is that of Fellegi and Sunter (1969), who compare records in pairs and decide with a likelihood ratio. Christen (2012) orders the process in steps: cleaning and normalizing, selecting which pairs to compare, comparing, classifying and evaluating. Binette and Steorts (2022) review the field and stress a point that proved decisive here: decisions about pairs do not by themselves form coherent entities, and the step from pairs to groups is a problem of its own.

**Comparing names.** String similarity measures have a long tradition in this field; Winkler (1990) extended Jaro's by rewarding common beginnings. This work uses three: one of words, Jaro-Winkler's and one of character trigrams.

**Choosing what to compare.** Comparing every pair is unfeasible once names run to thousands. Blocking restricts comparisons to the pairs most likely to match (Papadakis et al., 2020), and its cost is that a pair never proposed is never joined.

**Classifying.** Köpcke et al. (2010) compared methods with and without learning on real problems and found notable differences in quality. That is why the trained model is measured here against untrained baselines that use the same similarities: if it does not beat them, training adds nothing. There are also methods that learn the representation of the texts with deep networks. They were not tried: they need more labelled pairs than this work has, which are 701 positives in training, and with so few sites the variation between splits already dominates the comparison between two simple models.

**Evaluating.** In this problem nearly every pair is of different entities, so accuracy is uninformative. Precision, recall and their harmonic mean, F1, are used. Hand and Christen (2018) warn that F1 weighs precision and recall in a way that depends on the method evaluated; that is why the main table of results gives both beside F1.

**Clustering.** To go from pairs to groups, the simplest thing is to join everything that is connected, which amounts to single linkage. Its defect is chaining: a chain of links is enough to join very different elements. Average linkage, which requires the groups to resemble each other as a whole, mitigates it (Hastie et al., 2009). The first version of this system suffered that defect and the second corrects it.

### 2.4 Leakage and uncertainty in evaluation

Two precautions run through the work. The first is leakage: using in training something that will not be available when the model is used (Kaufman et al., 2012). The most likely leak here is that the spellings of one hospital fall on both sides of the split, and it is avoided by splitting by site, not by pair. The second is uncertainty: the pairs of one site are not independent, so the intervals are computed by resampling whole sites, with the bootstrap (Efron and Tibshirani, 1993).

### 2.5 Engineering of machine learning systems

Sculley et al. (2015) showed that, in a machine learning system, the model is a small part and the maintenance cost lies in what surrounds it: the data, the configuration and the dependencies. Kreuzberger et al. (2023) gather the principles of what is called MLOps, among them reproducibility, the versioning of data, code and models, and monitoring. This work adopts those principles at its scale, with common tools: scikit-learn (Pedregosa et al., 2011) for the model and MLflow (Zaharia et al., 2018) for experiment tracking. The model's documentation follows the proposal of model cards (Mitchell et al., 2019).

To watch whether the data change, the population stability index is used. Its usual thresholds, 0.10 and 0.25, are conventions with no associated error rate (Yurdakul and Naranjo, 2020), and are treated as such.

### 2.6 Where this work stands

| Approach | What it needs | In this work |
|---|---|---|
| Deterministic rules and normalization | Domain knowledge | Adopted as the first step and as a baseline |
| String similarities with a fixed threshold | Choosing the threshold | Adopted as a baseline |
| Supervised classifier over similarities | Hundreds of labelled pairs | Adopted: it is the model |
| Matching with deep networks | Thousands of labelled pairs | Not tried: the labels are lacking |
| Linking to a catalogue of organizations | A catalogue covering hospitals and institutes | Set aside as a method; the hospital catalogue helped the annotation |
| Clustering by connected components | Nothing more | Tried in version 1; it chains |
| Clustering by average linkage | The pairs' scores | Adopted in version 2 |

*Table 1. Possible approaches and their place in this work.*

No published and open work was found that resolves the names of the sites of one country in ClinicalTrials.gov and measures the result with labels. The search was not systematic: it was limited to queries on the subject in academic search engines. That is the gap this project addresses, on a small scale.

## 3. Data

### 3.1 The source

The source is the official ClinicalTrials.gov API, in its version 2. It is public, needs no account or key and is updated daily. The project began with AACT, its relational copy, and replaced it with the API in December 2026 because of an access problem with its hosted service; the API offers the same data with no account. The data of this work are those the registry had processed on 9 December 2026.

There are two auxiliary sources. The National Catalogue of Hospitals, of the Spanish Ministry of Health, was consulted during the annotation, and its file is not versioned. The annotation, which section 4.3 describes, is the project's own data.

### 3.2 The cohort

The cohort is the interventional oncology trials with at least one site in Spain, started from 2010 on, with actual enrollment reported and a completion date. "Oncology" is here what the registry indexes under the *Neoplasms* tree of the MeSH vocabulary, the medical thesaurus with which the registry classifies diseases; it also includes a few benign tumours.

The API's search works by words, so it is used only to bring a broad set: the trials that match the condition and the country. Every filter, those two included, is then applied exactly in code.

| Step | Trials |
|---|---|
| Oncology with a site in Spain | 6,046 |
| Interventional | 5,361 |
| With actual enrollment | 3,885 |
| Started from 2010 | 3,186 |
| With a completion date | 3,185 |

*Table 2. From the search to the cohort.*

Requiring actual enrollment leaves out the trials that have not reported it yet, which are mostly the recent ones. It is a known bias of the cohort: recent experience is under-represented.

Each extraction is pinned by a **manifest**: a versioned file with the date the registry processed the data, the search, the filters, the counts and a **fingerprint** of the content, which changes if a single datum changes. The extract itself is not versioned, because the registry's data are not redistributed in the repository apart from a small sample. So that anyone can reproduce the figures, the frozen extract is attached to a published release of the repository, and a versioned sample of 25 trials lets the whole pipeline run offline.

### 3.3 Terms of use and personal data

The registry's data are open. Its terms of use ask, when redistributing them, to cite the source, state the date they were processed, describe the modifications and claim no rights over them (ClinicalTrials.gov, 2023). The application cites the source and the date on its pages, and so do the repository's data reports. The project modifies by selection alone, changing no value, and applies its licence to the code only.

The registry holds names, telephone numbers and e-mail addresses of contacts and investigators. The product works with institutions, so those data are **not requested**: the extraction asks for a closed list of fields, and an automated test fails if a personal field appears. One borderline case remains. In 187 rows, which correspond to 107 names, the site's name carries a physician's title, nearly always because that is what the hospital or the practice is called. Those names are kept as the registry publishes them, are not linked to any other source, and are not shown on the application's pages, in its API or in its logs.

### 3.4 From raw data to usable data

The data pass through three layers, which the project calls Bronze, Silver and Gold, each with a clear rule about what may change:

| Layer | What it holds | Rule |
|---|---|---|
| Bronze | The records of the cohort's trials as the API returns them | Nothing is touched |
| Silver | Three typed tables: trials, site rows and MeSH terms | Types change, values never; rows are flagged, not dropped |
| Gold | The tables modelling consumes: site names, annotated pairs, participations and terms | Names are normalized and repetitions merged here |

*Table 3. The three data layers.*

Each table has a **contract**: the list of its columns, their types and their allowed values. If a table breaks it, the pipeline stops. The unit of observation is a site's participation in a trial: the cohort has 21,511 site rows and 40,521 rows of MeSH term per trial.

### 3.5 The quality of the names

The exploratory analysis measured the problems before deciding what to do with each:

| Problem | Rule | Measured effect |
|---|---|---|
| Empty site name | The row is kept, flagged | 1,007 rows (4.7 %) |
| A sponsor's placeholder in place of the name, such as "Research Site" | Flagged with a closed list of patterns; never matched | 5,323 rows (24.7 %) in 887 trials |
| Region nearly always empty | Not imputed | Missing in 77.2 % of the rows |
| A name repeated within one trial | Counts once | 78 rows |
| Unreliable city and coordinates | Measured, not corrected, and never proof of identity | A single point in Madrid gathers 5,400 rows and 1,457 names |

*Table 4. Quality problems of the site rows.*

The last row deserves an explanation. The registry's coordinates do not point at the hospital's building but at the centre of the municipality, so that every hospital in Madrid shares one point. And the city field contains typos and errors. That is why position is never used as proof that two names are the same site.

Of the 21,511 rows, 15,181 have an identifiable name: 70.6 %. It is the product's **coverage**, and it is declared on its pages, because a trial whose sites have no identifiable name cannot prove anyone's experience. Coverage is also a ceiling: the list of patterns does not detect every sponsor placeholder, as section 5.3 measures.

The chain of counts that leads from the rows to the sites is this:

| Step | How many |
|---|---|
| Site rows of the cohort | 21,511 |
| Rows with an identifiable name | 15,181 |
| Participations, counting once each name repeated in a trial | 15,103 |
| Distinct names, as written | 4,843 |
| Distinct names after normalization | 2,810 |
| Resolved sites | 921 |

*Table 5. From the site rows to the sites. The names are the identifiable ones only; with the sponsor placeholders, the distinct spellings are 5,735.*

### 3.6 What counts as experience

A site's experience in an indication is the trials it has taken part in that carry that indication. Three rules define it:

- **Indication.** A trial counts for a MeSH term if it carries it as its own or as an ancestor in the tree. A trial of a subtype of lung cancer also counts for lung cancer.
- **Phase.** A trial of phases 1 and 2 counts for both phases.
- **Withdrawn trials.** A trial the registry gives as withdrawn was cancelled before enrolling anyone, so it proves no site's experience. The rule reads the status the registry publishes, not the number of patients: a trial terminated early did enrol, and is still counted.

The third rule was adopted late, after the screens were designed, and section 5.8 measures its effect.

## 4. Method: identifying the sites

### 4.1 Approach

The problem is posed as a binary classification of pairs: given two of the registry's names, do they refer to the same site? Then a rule that is not learnt groups the pairs into sites. The process has five steps: the first four are those of the literature (Christen, 2012), and the fifth, clustering, is the one that proved decisive here.

1. **Normalize** each name.
2. **Block**: choose which pairs of names are compared.
3. **Compare**: compute three similarities for each pair.
4. **Classify**: score each pair and decide.
5. **Cluster** the pairs into sites.

Throughout the chapter, a **name** is the text with which a trial designates a site, a **spelling** is each distinct way of writing it, and a **site** is the entity: the hospital with its institutes.

### 4.2 Normalization

Normalization is deterministic and decides no identities: two names that normalize alike are treated as the same, and everything else is left to the classifier. It applies rules that unify apostrophes, remove the codes the sponsor adds, remove the service or department appended to the name, lower the case, fold accents and expand the abbreviations of hospital forms.

| Example name | After normalization |
|---|---|
| `Hosp. Univ. Vall d'Hebron; Servicio de Oncologia` | `hospital universitario vall d'hebron` |
| `Hospital Universitario 12 de Octubre ( Site 0401)` | `hospital universitario 12 de octubre` |
| `HOSPITAL UNIVERSITARIO LA PAZ - Oncology Dept.` | `hospital universitario la paz` |
| `C.H.U. de Santiago` | `complejo hospitalario universitario de santiago` |
| `Vall d’Hebron University Hospital` | `vall d'hebron university hospital` |

*Table 6. Examples of normalization, with names built to illustrate each rule.*

The first row and the last show the limit of the rules: the two names refer to the same hospital and are still different after normalization. Joining them is the classifier's work.

### 4.3 The annotation

The labels come from a sample of 476 names, drawn once and stratified by frequency, because most names appear very few times and a random sample would hardly include them:

| Stratum | Occurrences of the name | Names in the cohort | Names in the sample |
|---|---|---|---|
| Frequent | 10 or more | 276 | 276 |
| Middle | From 2 to 9 | 1,332 | 100 |
| Tail | One | 4,127 | 100 |

*Table 7. The annotated sample, by frequency stratum.*

Each name received its site from an assisted proposal, with a note for each name, that the author reviewed and accepted; the annotation was not timed. The criterion of identity is the campus: a hospital, its research institutes and its foundation are one site, because they share investigators and patients, which is what determines experience. Two names of the same site form a positive pair; two of different sites, a negative one.

Of the 476 names, 61 turned out to be sponsor placeholders that name no site and 17 were ambiguous: they refer to more than one site. The remaining 398 name 108 sites.

A campus dictionary, whose rows the author approved one by one, lists the institutes whose name shares no word with their hospital's. No name similarity can join those cases. The dictionary is applied after clustering, so that a campus name cannot drag unrelated names along during the clustering.

The annotation has two limits that should be declared from the start. One person reviewed it, with no second person to measure agreement. And it started from an assisted proposal: the labels are those the author accepted, and what the proposal took to be alike may have passed into them wherever the author did not correct it.

### 4.4 The split by site

The annotation is split between training and test **by site, not by pair**: each site goes whole to one side. So the model is measured on hospitals it has not seen, which is what will happen when it is used, and the leak section 2.4 describes is avoided.

The split assigns 40 % of the sites to training and 60 % to test, by a stratified draw with a fixed seed. The test side receives more sites because the model is simple and what is scarce is the data to evaluate it. There is one deliberate exception: the sites whose names were used to develop the normalization rules always go to training, because they had already been looked at. Two names used in that development belong to sites the draw sent to test, and enter no pair; that is why table 8 counts two names fewer than those 398.

| Set | Sites | Names | Pairs | Positive pairs |
|---|---|---|---|---|
| Training | 44 | 166 | 13,695 | 701 |
| Test | 64 | 230 | 26,335 | 689 |

*Table 8. The split of the annotation.*

The sample, the labels, the split and the campus dictionary were frozen before the first fit. Their fingerprints are kept with the model: a training made with other files does not reproduce the stored result, and the program stops without writing anything.

### 4.5 Blocking

With 2,810 normalized names there are nearly four million possible pairs. Blocking proposes as candidates only the pairs that share some **key**. Each name generates keys of three families:

- **Words.** Each significant word of the name, without the very common ones such as "hospital". It survives a misspelt city.
- **Prefix and city.** The first four letters of the longest word, joined to each city the name was registered with.
- **Trigrams.** The groups of three letters of each significant word. They survive a typo or a glued spelling.

A key shared by too many names is discarded, because it alone would generate tens of thousands of uninformative pairs. The result is 782,683 candidate pairs.

The city takes part here, and only here: as a hint to propose pairs, never as proof of identity. The classifier uses no geographic variable.

### 4.6 Similarities

The model receives three similarities between the two normalized names, all between 0 and 1, computed with the RapidFuzz library:

- **Of words** (`token_set`). It compares the sets of words of the two names: those they share and those each has left over, regardless of order and repetitions.
- **Jaro-Winkler**. It counts the common characters and their transpositions, and rewards the two names beginning alike.
- **Of trigrams** (`char_trigram`). The cosine between the profiles of groups of three letters of the two names.

Each captures a kind of variation: the order of the words, typos and abbreviations.

### 4.7 Models and baselines

Three untrained baselines and two families of models were compared, all on the same pairs:

- **B1**: the two names are equal as registered.
- **B2**: they are equal after normalization.
- **B3**: the mean of the three similarities reaches 0.85, a threshold fixed before annotating.
- **Logistic regression**: linear and interpretable.
- **Gradient-boosted trees**: they capture non-linear relations.

Each baseline isolates one piece: the registry as it is, the normalization, and the similarities without learning. B1 is zero by construction, because each annotated pair joins two different names; it is kept as a reference, but the informative comparisons are those with B2 and B3.

The logistic regression estimates the probability that a pair is of the same site as

`p = σ(β₀ + β₁·words + β₂·jaro_winkler + β₃·trigrams)`

where σ is the logistic function. The pair is joined if `p` reaches a decision threshold.

Both models use their default configuration, the trees without early stopping, and no hyperparameters are searched: with 701 positive pairs, a search would fit the noise.

**Cross-validation.** It has five folds, also formed by site, inside the training set. Because the folds are formed by site, only the pairs whose two names fall in the same fold can be validated: 2,992 of the 13,695, among them the 701 positives. To make up for the negatives lost that way, each negative pair is weighted by 5.5, which approximately restores the class balance of the training set. The predictions each model makes on the fold it did not see when fitted are called here **out of fold**.

**Threshold.** Each model's decision threshold is the one that maximizes its out-of-fold F1, over a grid of values.

### 4.8 Rules written before measuring

Three rules were fixed in writing before any model was fitted, so that the result could not choose the rule:

- **Choice of family.** The trees win only if their F1 exceeds the logistic's by more than the logistic varies between folds. In doubt, the simpler model wins.
- **Success criterion.** The classifier must beat the three baselines in F1 in the middle and tail strata, with an interval of the difference that excludes zero. They are the strata that matter: most names are infrequent.
- **A single evaluation.** The test set is evaluated once. Any later run must be declared, with its reason.

### 4.9 From pairs to sites

The last step turns the scored pairs into sites. There were two versions.

**Version 1.** All the names connected by some pair that reached the decision threshold were joined: single linkage. To hold back chains it had a **guard**: a link with a score below a **strict threshold** could not join two groups of ten names or more. The strict threshold is the lowest score from which, out of fold, at least 95 % of the pairs are of the same site.

**Version 2.** After seeing that version 1 chained different hospitals together, four ways of forming the sites were compared, from the simplest to the most elaborate:

- **B2**: the normalized name, clustering nothing.
- **C0**: version 1's clustering.
- **C1**: like C0, but a weak link never joins a group of ten names or more to another, whatever the other's size.
- **C2**: average linkage over the scored candidate pairs.

Average linkage works like this. At the start each name is a group. At each step the mean of the scores of the candidate pairs between each two groups is computed, and the two groups with the highest mean are merged. The process ends when no mean reaches the decision threshold. A pair that blocking never proposed has no score and does not count, for or against. The difference from single linkage is that one similar pair is no longer enough: the two groups must resemble each other on average. At the end the campus dictionary is applied.

The rule of choice was also written before the candidates were measured. It uses the training labels alone. A candidate is eligible if its end-to-end precision does not fall more than 0.05 below that of B2, whose measured precision is 1.000; that is, the clustering may not add many false merges to those the classifier already makes. Among the eligible, the one with the highest F1 wins, and in a tie, the simplest.

This rule has a weakness that is declared: it was fixed already knowing version 1's results on the test data. It is therefore not a pre-registration.

### 4.10 The signals of uncertainty

A resolved site is a group of names the system treats as one hospital, and it can be wrong in two ways. Each has its **signal**, defined with the strict threshold and fixed before measuring:

- **Possible mixture.** If a site's names, joined only by links that reach the strict threshold, form more than one group, the site may include more than one hospital.
- **Unmerged variants.** If two different sites are connected by some pair of names that reaches the strict threshold and that the clustering did not merge, one may be a spelling of the other, and its experience has not been added.

In the application, each signal is shown with a **mark** beside the site.

## 5. Evaluation and results

### 5.1 Model selection

The selection was made with the cross-validation of section 4.7, inside the training set.

| System | Precision | Recall | F1 | Threshold |
|---|---|---|---|---|
| B1 | — | 0.000 | 0.000 | — |
| B2 | 1.000 | 0.174 | 0.296 | — |
| B3 | 0.932 | 0.643 | 0.761 | 0.85, fixed |
| **Logistic regression** | 0.950 | 0.750 | **0.839** | 0.35 |
| Boosted trees | 0.958 | 0.722 | 0.823 | 0.80 |

*Table 9. Out-of-fold results, in the training set.*

The trees fall 0.015 below the logistic. The logistic's F1 goes from 0.699 to 0.939 depending on the fold, a variation of 0.240, and the rule chooses the logistic regression. That variation is itself a result: with so few sites, F1 depends heavily on which fall in each fold.

The rule has a defect that was seen when it was applied. With a variation of 0.240, the trees would have needed an F1 above 1 to win: the rule could not choose them. The choice stands by another route, because the trees do not beat the logistic in any fold or any stratum either, but a future rule must be able to choose either family.

![Out-of-fold F1 by threshold](../entregas/img/03_f1_por_umbral.png)

*Figure 1. Out-of-fold F1 against the decision threshold, for each family, with the threshold chosen.*

**The coefficients.** The final fit, on every training pair, gives these coefficients:

| Term | Coefficient |
|---|---|
| Intercept | −7.286 |
| Word similarity | 7.734 |
| Jaro-Winkler similarity | −7.942 |
| Trigram similarity | 8.877 |

*Table 10. Coefficients of the logistic regression.*

The Jaro-Winkler coefficient is negative, and it is so in all five folds. It does not mean that resemblance subtracts: the three similarities are correlated, and the model uses this one to correct the other two. A plausible reading is that two names with the same beginning, such as two different "Hospital Universitario", have a high Jaro-Winkler without being the same site. The variable is kept, and the model is judged by what it predicts.

**The score is not a calibrated probability.** Figure 1 shows the threshold chosen, 0.35. Out of fold, of the pairs with a score between 0.3 and 0.4, 0.560 are of the same site; between 0.5 and 0.6, 0.887; and from 0.6 up, all of them. No pair reaches 0.9. That is why the strict threshold of section 4.9, which the initial plan set at a score of 0.95, was restated before the final fit and the evaluation as an observed share of right answers, which for this model gives 0.60.

**Promotion.** In the model registry, the logistic regression replaced B3 as the model in use before the evaluation, by a written promotion rule: its out-of-fold F1 was higher on the same pairs.

### 5.2 The single evaluation

The test set, 64 sites, was not used to fit or to choose anything, and it was evaluated once. The class "same site" is rare: from 2.3 % to 2.8 % of the test pairs, depending on the stratum. Each figure carries a 95 % interval computed over 1,000 resamples of sites.

| System | Precision | Recall | F1 |
|---|---|---|---|
| B2 | 1.000 | 0.199 (0.133 to 0.293) | 0.332 (0.234 to 0.453) |
| B3 | 0.745 (0.505 to 0.922) | 0.543 (0.413 to 0.685) | 0.628 (0.481 to 0.751) |
| **Classifier** | 0.852 (0.667 to 0.973) | 0.628 (0.510 to 0.757) | **0.723** (0.611 to 0.819) |

*Table 11. The pairwise systems on the 26,335 test pairs, with their 95 % interval. B1 is zero by construction.*

| Stratum | B2 | B3 | Classifier |
|---|---|---|---|
| Middle | 0.253 | 0.564 | **0.653** |
| Tail | 0.308 | 0.592 | **0.693** |
| Frequent | 0.391 | 0.683 | 0.781 |

*Table 12. F1 in the test set, by stratum. A pair's stratum is that of its less frequent name.*

**The success criterion is met.** The classifier beats the baselines in the middle and tail strata, and the interval of the difference excludes zero in every case. The smallest differences are against B3: 0.089 in the middle stratum, with an interval from 0.007 to 0.189, and 0.101 in the tail, from 0.043 to 0.186. Over all pairs, the difference in F1 against B3 has an interval from 0.036 to 0.179.

Figure 2 shows why one must look at the interval of the difference and not at those of each system: the intervals of the classifier and of B3 overlap, but the difference, measured on the same resamples, is positive.

![F1 on test by stratum and system](../entregas/img/03_f1_por_estrato.png)

*Figure 2. F1 in the test set, with its 95 % interval.*

Two reservations go with this result. The improvement is real, but it may be small: the interval of the middle stratum begins at 0.007. And the comparison with B3 mixes two things, because B3's threshold was fixed beforehand and the classifier's was chosen with the training data. It was not measured how much of the improvement is due to learning and how much to the choice of threshold.

### 5.3 The errors

In the test set there were 75 false merges and 256 missed merges.

**Blocking.** Of the missed merges, 76 are pairs that blocking never proposed. Blocking keeps 613 of the 689 positive test pairs, a recall of 0.890: 0.915 in the frequent stratum, 0.849 in the middle and 0.885 in the tail. It is a ceiling for everything that comes after.

**Reading the errors.** The author read the 20 false merges with the highest score and the 20 missed with the lowest, with a closed list of categories fixed before evaluating:

| Category | False merges | Missed merges |
|---|---|---|
| Generic name | 20 | 0 |
| Acronym | 0 | 13 |
| Institute or service against its hospital | 0 | 7 |

*Table 13. Reading of the clearest errors.*

The false merges pair generic names that only the city tells apart: 11 of the 20 include "Complexo Hospitalario Universitario" with no city. The missed ones are of only two sites, with names that share no word: an acronym against its full name, and an oncology service against the hospital that hosts it. No name similarity can resolve those cases. The city, which the classifier does not use because it is badly reported, is the natural candidate for a later version.

**The sponsor placeholders.** The list of patterns of section 3.5 detected 57 of the 61 placeholders the author marked while annotating: a recall of 0.934, which falls to 0.833 in the middle stratum and is 0.941 in the tail. Those that escape pass for sites.

### 5.4 End to end: the failure of version 1

The classifier met its criterion, but the product does not show pairs: it shows sites. Measured end to end on the test pairs, after blocking, classifying and clustering, version 1's system had a precision of 0.050 with a recall of 0.974. Without the guard, precision was 0.029. The campus dictionary changed none of those figures.

The cause is transitivity. A chain of links, each between two similar names, is enough to join different hospitals, and the generic names of table 13 make excellent links. In the full cohort, the largest resolved "site" gathered 3,255 of the 4,843 spellings with an identifiable name, 67.2 %, and among them those of three large hospitals that the annotation separates.

The rules written before evaluating forbade changing anything at that moment, and the result was presented as it was: the classifier meets its criterion, the system does not suffice yet. The selection had optimized F1 by pairs, and not the quality of the sites that come out of clustering them.

### 5.5 The choice of the clustering

The rule of section 4.9 was applied on the 13,695 training pairs:

| Candidate | Precision | Recall | F1 | Eligible | Spellings of the largest site |
|---|---|---|---|---|---|
| B2: no clustering | 1.000 | 0.174 | 0.296 | Yes | 59 |
| C0: version 1's | 0.075 | 0.996 | 0.139 | No | 3,255 |
| C1: with a brake on large groups | 0.103 | 0.969 | 0.186 | No | 2,764 |
| **C2: average linkage** | 0.991 | 0.626 | **0.767** | Yes | 183 |

*Table 14. Choice of the clustering, end to end, with the training labels.*

The two variants of single linkage chain and are not eligible. Average linkage keeps nearly all the precision and clearly beats no clustering. The largest site goes from 3,255 spellings to 183.

A warning about the comparison: the clusterings are measured on pairs the classifier was trained with, and B2 does not use the classifier. That bias favours the clusterings.

### 5.6 Version 2 on the test data

Version 2 was reviewed afterwards on the test set, which had already been seen. It is not a second evaluation: it is a post-evaluation analysis, kept in its own file and labelled as such. Table 15 gathers every system on the same pairs.

| System | Measured | Precision | Recall | F1 |
|---|---|---|---|---|
| B3 | By pairs | 0.745 | 0.543 | 0.628 |
| Classifier | By pairs | 0.852 | 0.628 | 0.723 |
| Version 1 | End to end | 0.050 | 0.974 | 0.095 |
| Version 2, post-evaluation analysis | End to end | 0.857 (0.630 to 0.987) | 0.495 (0.353 to 0.686) | 0.627 (0.480 to 0.773) |

*Table 15. Every system on the test pairs. The first two rows are the single evaluation; the last, a post-evaluation analysis.*

Four readings of that table, none of them comfortable:

- **Version 2 corrects the failure.** It is right in six of every seven pairs it joins, where version 1 was right in one of every twenty.
- **Clustering costs recall and gives no precision.** End to end, version 2 has practically the same precision as the pairwise classifier and less recall: 0.495 against 0.628. The difference in F1 between the two has an interval from −0.095 to 0.251, which includes zero.
- **Version 2's end-to-end F1, 0.627, is that of B3 by pairs, 0.628.** The same clustering was then measured fed by B3 instead of the classifier. With 64 test sites, the whole system with the trained model cannot be told apart from the same system fed by baseline B3 (difference 0.049, interval from −0.036 to 0.134): what the model adds to the whole system is not shown. It is a post-evaluation analysis on test data already seen. Fed by B3, the clustering is right more often in what it joins (precision of 0.932 against 0.857) and joins less (recall of 0.419 against 0.495).
- **The training figures were optimistic.** Precision goes from 0.991 in training to 0.857 on test, and F1 from 0.767 to 0.627.

By stratum, version 2's F1 is 0.664 in the frequent one, 0.549 in the middle and 0.632 in the tail.

For whoever uses the product, the consequence is that a site's figure may fall short: version 2 leaves unjoined half of the pairs of names of one hospital. It is a preferable error to version 1's, which credited one hospital with the trials of others, and it is the one that justifies the signal of unmerged variants.

### 5.7 The resolved sites

With version 2, the 2,810 names to resolve form 921 sites. As names are joined, the 15,103 participations become 14,902 rows of site and trial.

The site with the most spellings gathers 183 and carries the signal of possible mixture; the hospital with the most trials in the example gathers 170.

The two signals of uncertainty were measured with the training labels:

- **Possible mixture.** 138 of the 921 sites carry it, about one in seven. It separates little: the precision of the pairs is 0.987 inside the sites with the signal and 0.995 outside. It serves to say where to look, not to assert an error.
- **Unmerged variants.** There are 478 connected pairs of sites, which touch 337 sites, more than a third. Of the 81 training pairs of names behind those links, 79 were of the same site. The signal is nearly always right, and it still fails: in the detail of the hospital with the most trials in the example, the names of two other hospitals appear among its similar names.

One case shows what recall costs. Of the three spellings of the introduction, one, "Hosp Univ Vall D Hebron", was not joined to its hospital: it appears among its similar names not added, with 36 trials of the example indication (figure 4). The product does not add them; it shows them alongside for the user to decide.

There is no external reference against which to check whether 921 sites is a plausible number for Spain: the product counts as different sites the hospitals whose spellings it has not joined, so the real number is lower.

### 5.8 The effect of leaving withdrawn trials out

The rule of section 3.6 changed the product's figures. In the cohort, 24 withdrawn trials with an identified site are left out, and the experience goes from 14,902 to 14,815 rows of site and trial.

In the example indication, non-small-cell lung cancer, 264 sites in 279 trials become 262 sites in 276. 16 sites change their figure, none by more than 2 trials, and 2 of them are left with none. The indication appears in 459 trials of the cohort: 276 prove some site's experience, and the rest, four in ten, have no site with an identifiable name or were withdrawn.

## 6. The product

### 6.1 For whom and for what

The product is aimed at whoever prepares the selection of sites for an oncology trial at a small or mid-sized sponsor, a mid-sized contract research organization or an academic group. With a new protocol, that person must propose a list of candidate sites and defend it before their team.

The product lets them decide which sites to send the feasibility questionnaire to first, and with what evidence to defend that shortlist: the specific trials, which anyone can open in the registry. It does not decide for them.

### 6.2 The journey

There is one journey, with no account and no configuration:

1. **Search** for an indication, chosen among the registry's terms with suggestions while typing, and a phase if wanted.
2. **See** the table of sites: how many trials prove each one's experience, in which years, and which (figure 3).
3. **Check**: open a site to see its trials and the registry's names attributed to it (figure 4), or open a trial in the registry.
4. **Download** the list, with every trial of each site.

The sites are ordered by number of trials. The page says that this order is not a ranking: it measures neither quality nor recruitment capacity.

![The application's main screen](../entregas/img/05_resultados.png)

*Figure 3. The main screen with the full cohort: the sites with experience in non-small-cell lung cancer, the four cautions and the trials that prove each figure.*

### 6.3 Design decisions

The design's principle is that users must be able to check what they see and to know how far to trust it. Each screen decision was taken against an alternative:

| Decision | Alternative discarded | Reason |
|---|---|---|
| Indication chosen among the registry's terms | Free text in Spanish | Without an exact match it would seem there are no sites when there are |
| Results in a table | Cards or a map | Comparing figures needs columns; the registry gives the city, not the hospital's position |
| No rank column | A numbered ranking | The rank would be read as the site's quality |
| Three linked trials per row and a link to the rest | Evidence behind a click | Being able to verify each figure is the product's value proposition |
| Cautions always visible | A collapsible note | A folded note goes unnoticed |
| Uncertainty with a symbol and words | A coloured score, or hiding the doubtful | The score is not a probability; colour alone excludes those who cannot tell it; hiding removes evidence |
| A single chart: each row's bar | A series by year | The data under-represent recent years and it would look like a decline |
| Downloading the list | Saved lists and accounts | The task ends in a report made elsewhere |

*Table 16. Design decisions and their alternatives.*

Four fixed **cautions** accompany the search and the detail: experience is not performance; each figure depends on which names the model joined; the data are partial; and withdrawn trials do not count.

![A site's detail](../entregas/img/05_detalle_de_centro.png)

*Figure 4. A site's detail: the registry's names attributed to it, the similar names that were not added, and its trials.*

The signals of section 4.10 reach the user as two marks. The mark △, "may include another hospital", accompanies the sites with a possible mixture and invites a review of their names. The mark ≈, "similar names not added", lists the connected sites that were not joined, each with its trials, for the user to decide whether they are the same hospital. A generic name is marked apart, and a name that carries a physician's title is not shown.

The pages are in Spanish, work without JavaScript and can be used with the keyboard. An automated test checks that each text colour reaches the AA contrast of the accessibility guidelines (W3C, 2018).

### 6.4 The application

The application is a single service that serves the pages and a JSON API from the same functions:

| Route | What it returns |
|---|---|
| `/` | The search and its results |
| `/centro/{id}` | A site's detail |
| `/preseleccion.csv` | The download of a search |
| `/api/indications`, `/api/sites`, `/api/sites/{id}` | The same, as JSON |
| `/api/pairs` | The model's score and decision for two names |
| `/health` | The service's state and which data it serves |

*Table 17. The application's routes.*

Inference is therefore of two kinds. In batch, the sites of the whole cohort are resolved once and stored. Online, the API scores a pair of names on request.

Two decisions support the application's reliability. Before serving anything, it checks each table against the versioned manifests and the model against the model registry, and refuses to start if anything does not match. And it always says what it serves: the pages and the health route state whether the data are the demonstration sample or the full cohort, their date and the manifest's fingerprint.

## 7. Engineering and MLOps

The product is a single service, with no database and no orchestrator. Everything that happens before it is a batch step that leaves a file and, versioned, a summary of that file with its fingerprint (figure 5). This chapter describes how it is guaranteed that those steps can be repeated, how the model is managed, and how the product is packaged and watched.

![SiteForge's architecture](../entregas/img/06_architecture.svg)

*Figure 5. The architecture. Each batch step leaves a file and its versioned summary; a single service serves the result to a person, to another program and to the logs.*

### 7.1 Reproducibility

The principle of the whole project is that a result is worth something only if another person can reproduce it. It is made concrete in four practices:

- **Pinned dependencies.** Each library has its exact version, and a lock file pins the indirect ones too.
- **Data pinned by their fingerprint.** Each extraction and each table has a versioned manifest. The data are not versioned; what is versioned is how to obtain them and how to know they are the same.
- **Results that are not overwritten**, as section 1.5 describes.
- **Fixed seeds** in everything that has randomness.

A short path leads from the repository to the full cohort: the frozen extract is downloaded, and a single command checks its fingerprint, builds the tables, trains the model and resolves the sites, comparing each step with its versioned file. On a laptop it takes about a minute.

### 7.2 The model's lifecycle

Experiments are tracked with MLflow, and the model is kept in its model registry with two aliases: the model in use (champion) and the challenger. The first version is a baseline, B3. The second, the logistic regression, replaced it by a written promotion rule: the challenger wins only if its out-of-fold F1 is strictly higher on the same pairs. A versioned copy keeps the versions, the fingerprints of the training data and the decision.

Retraining is manual, and its triggers are written down: the drift alert firing, a new round of annotation being frozen, or a later extract being adopted as the cohort.

### 7.3 Quality and continuous integration

Each change passes an automated review before entering the main branch, which is protected and requires that review to pass. It checks the style, the types, more than eight hundred automated tests with a minimum coverage of 90 %, both notebooks, the dependencies with known vulnerabilities and the presence of secrets. It also builds the container image, starts it and reads its health route.

One class of tests deserves mention. Each deliverable of the project from the second on, the model card and this document have a test that extracts their decimal figures and those above one hundred, and checks that all of them are in a versioned file. A document cannot quote a measurement the project has not stored.

### 7.4 Packaging

The product is packaged in a container image that is built with only what is in the repository. Its build runs the product's steps on the sample of 25 trials, which resolves 94 names into 71 sites: it builds the tables, trains the model from the annotation and resolves the sites. **If the trained model is not the model registry's, the build fails.** The final image holds only what the application serves; the annotation stays in the build stage. It runs as an unprivileged user and has a health check.

The image serves the sample only and states on its pages that they are demonstration data. The full cohort never travels inside an image: it is mounted as a volume, and the application checks it as it checks the sample.

The code is also ready to be distributed as a Python package, which holds no data, no annotation and no model. Its publication and the image's are made from an automated workflow that is triggered only by a tag the author creates. The package's publication was rehearsed on a test index; the image's has not been run yet.

### 7.5 Observability

The application writes one JSON line to its logs for each request and for each scored pair. A name with a physician's title is replaced by a placeholder there too. A metric is derived from those lines: the requests by route and status, and the histogram of the scores.

For drift, the histogram of the scores the model gives to the new names of a later extract of the registry is compared with the cohort's, by the population stability index, and an alert fires from 0.25.

Two warnings are obligatory. **The traffic is simulated**: nobody has used the application, and the metric was obtained by replaying the sample's searches and pairs against the service. And the first drift measurement says little: the later extract was taken five days after and held 3 new names; the 2,492 pairs that hold one were scored, against the cohort's 782,683, and the index was 0.025. That shows the check works on real data, not that the model is stable over time.

Appendix E gathers the maturity diagnosis with which the programme assesses this part.

## 8. Discussion

### 8.1 What the results say

**About the model.** The result agrees with what the literature leads one to expect of a problem with few labels. A simple classifier over string similarities beats the same similarities with a fixed threshold, as in the comparisons of Köpcke et al. (2010), and a more flexible model does not improve on it. With 44 training sites, the difference between families is smaller than the variation between splits.

**About the system.** Version 1's failure is the one Binette and Steorts (2022) describe: reasonable decisions about pairs that, closed by transitivity, form absurd entities. The correction is also the textbook one, average linkage. What this work adds is the measurement of both in a real case, and the finding that the success criterion, defined on pairs, gave no protection against that failure.

**About the measure.** The warning of Hand and Christen (2018) about F1 holds here in a practical way. Two systems with the same F1, B3 by pairs and version 2 end to end, make very different errors: one joins with low precision and the other with low recall. For the user they are not equivalent, and that is why the product was designed around the error it makes: figures that may fall short, with the pending spellings in view.

**About the product.** The product does not assert "these are the sites with experience". It asserts something more modest and checkable: "these trials, which you can open, ran in sites whose names the model considers the same hospital; review those that carry a mark".

### 8.2 Limits

- **Experience is not performance.** The product says where a site has worked, not how many patients it enrolled or with what quality.
- **Coverage is partial, and it is a ceiling.** Only 70.6 % of the site rows have an identifiable name, some sponsor placeholders escape the list and pass for sites, and the cohort leaves out the trials that have not reported their enrollment yet.
- **One annotator, from a proposal.** The labels are those the author accepted from an assisted proposal, with no second person to measure agreement. Every measurement depends on them.
- **Few sites.** The test set has 64 sites, and a single site contributes 19.7 % of its positive pairs. The intervals are wide and reflect that scarcity.
- **The model's contribution to the system is not isolated.** The clustering of version 2 fed by the baseline B3 remains to be measured.
- **One country and one area.** Nothing guarantees that the model serves other countries, with other languages and other naming conventions.
- **No users.** The design comes from the author's experience. It has not been tested with the people it is aimed at.
- **No deployment.** The product runs on one machine. Observability rests on simulated traffic.

### 8.3 Threats to validity

**To the conclusions about the model.** The test set was evaluated once, and that evaluation is the only one that supports the claim that the classifier beats the baselines. Everything decided afterwards, version 2's clustering included, was decided already knowing how that evaluation had gone. Version 2's rule uses training labels alone, but its design is not independent of what had been seen. That is why its test figures are not presented as an evaluation.

**To the comparison with the baselines.** B3's threshold is fixed and the classifier's was chosen with data; the measured improvement mixes both. And the rule for choosing the family could not choose the trees.

**To the measure.** F1 by pairs gives more weight to the sites with many names, because they generate more pairs. The results by stratum and the intervals by site mitigate that effect without removing it.

**To the sample against the cohort.** The annotated pairs come from a sample with every frequent name and only a small part of the tail ones. The share of positive pairs and the mix of cases are not the cohort's, so the measured precision and recall do not carry over directly to the 921 sites.

**To the annotation.** A systematic error of the annotator, for example in the treatment of research institutes, would carry over to every measurement. Besides, whoever annotated is whoever designed the normalization and the similarities: their idea of which names resemble each other may have influenced the labels. And the labels started from an assisted proposal, whose criterion may have stayed in them.

**To generalization.** The cohort is a dated snapshot of the registry. The registry changes daily, and the drift check is for now only a mechanism.

### 8.4 Ethics and privacy

The project works with institutions and avoids personal data by design: it does not request them, and an automated test checks it. It is the direct application of the data minimization principle of the General Data Protection Regulation (European Union, 2016). The site names that carry a physician's title are names of institutions as the registry publishes them; even so, the application does not show them and they are not linked to other sources.

There is a risk of another kind: that an ordered list is read as a ranking of quality. A small and excellent site may have little registered experience, and a site with many joined spellings may look better than it is. The design responds by removing the rank column, by saying on the page itself that the order does not measure quality, and by showing the evidence behind each figure. That reduces the risk, but does not remove it.

The data are public and are used under the registry's terms, with their attribution on the application's pages.

## 9. Conclusions and future work

### 9.1 The objectives, one by one

| Objective | Result | Where |
|---|---|---|
| 1. Data | Met: a cohort pinned by its fingerprint, tables under contract, no personal data requested | Chapter 3 |
| 2. Model | Met: the classifier beats the baselines in a single evaluation, with the criterion fixed beforehand. The improvement may be small | Sections 5.1 and 5.2 |
| 3. System | Half met: version 2 forms usable sites, but loses half of the merges and has only a post-evaluation analysis, not an evaluation | Sections 5.4 to 5.7 |
| 4. Product | Met as a build: the application exists and flags its uncertainty. It has not been tested with users | Chapter 6 |
| 5. Engineering | Met: everything reproduces from the repository. Publication is pending | Chapter 7 and appendix E |

*Table 18. How far the objectives of section 1.3 are met.*

### 9.2 Conclusions

1. **The question can be answered with public data, with limits that must be shown.** The registry lets one know where each trial ran, and a simple classifier joins a good part of each hospital's spellings. What it does not allow is measuring a site's performance.
2. **A simple model is enough to compare names.** A logistic regression over three similarities beats the baselines and is not beaten by a more complex model. With few annotated sites, the variation between folds weighs more than the choice of family.
3. **Evaluating the pairs is not evaluating the system.** The most useful result of the work is a failure: a classifier that met its criterion fed a clustering with a precision of 0.050. What the user sees is sites, and that is where one must measure.
4. **Writing the rules before measuring has a cost and is worth it.** It prevented correcting version 1 at the moment, and forced an uncomfortable result to be presented. In return, each figure of this document means what it says.
5. **Uncertainty can be designed.** A system that makes mistakes can still be useful if it says where it may be wrong and lets one check.

### 9.3 Future work

- **Isolate the model's contribution** with more test sites: fed by B3, the clustering has been measured and cannot be told apart with 64. A B3 with its threshold chosen with data remains.
- **Improve recall.** Use the city as a signal for the classifier, once cleaned, and extend the dictionary of acronyms and institutes, which are the errors the reading identified.
- **A clean evaluation of the clustering.** Annotate a new, unseen set of sites to measure version 2 without the reservation it carries today.
- **A second annotator**, to measure agreement and the quality of the labels.
- **Test the product with users**, starting with whether the two marks of uncertainty are understood as intended.
- **Search for a site by its name** and offer Spanish synonyms for the indications.
- **Extend the cohort** to other therapeutic areas, other countries and other registries, measuring again in each.
- **Return to the original scope**: predicting recruitment would need a source that publishes recruitment per site, which the registry does not offer.

## References

Binette, O., & Steorts, R. C. (2022). (Almost) all of entity resolution. *Science Advances*, 8(12), eabi8021. <https://doi.org/10.1126/sciadv.abi8021>

Christen, P. (2012). *Data matching: Concepts and techniques for record linkage, entity resolution, and duplicate detection*. Springer. <https://doi.org/10.1007/978-3-642-31164-2>

ClinicalTrials.gov. (2023). *Terms and conditions*. U.S. National Library of Medicine. <https://clinicaltrials.gov/about-site/terms-conditions>

Efron, B., & Tibshirani, R. J. (1993). *An introduction to the bootstrap*. Chapman & Hall.

European Union. (2016). Regulation (EU) 2016/679 of the European Parliament and of the Council of 27 April 2016 on the protection of natural persons with regard to the processing of personal data (General Data Protection Regulation). *Official Journal of the European Union*, L 119.

Fellegi, I. P., & Sunter, A. B. (1969). A theory for record linkage. *Journal of the American Statistical Association*, 64(328), 1183–1210.

Getz, K. A. (2012). Enrollment performance: Weighing the "facts". *Applied Clinical Trials*, 21(5).

Hand, D., & Christen, P. (2018). A note on using the F-measure for evaluating record linkage algorithms. *Statistics and Computing*, 28(3), 539–547. <https://doi.org/10.1007/s11222-017-9746-6>

Hastie, T., Tibshirani, R., & Friedman, J. (2009). *The elements of statistical learning: Data mining, inference, and prediction* (2nd ed.). Springer.

Huang, G. D., Bull, J., Johnston McKee, K., Mahon, E., Harper, B., & Roberts, J. N. (2018). Clinical trials recruitment planning: A proposed framework from the Clinical Trials Transformation Initiative. *Contemporary Clinical Trials*, 66, 74–79. <https://doi.org/10.1016/j.cct.2018.01.003>

Kaufman, S., Rosset, S., Perlich, C., & Stitelman, O. (2012). Leakage in data mining: Formulation, detection, and avoidance. *ACM Transactions on Knowledge Discovery from Data*, 6(4), article 15. <https://doi.org/10.1145/2382577.2382579>

Köpcke, H., Thor, A., & Rahm, E. (2010). Evaluation of entity resolution approaches on real-world match problems. *Proceedings of the VLDB Endowment*, 3(1), 484–493. <https://doi.org/10.14778/1920841.1920904>

Kreuzberger, D., Kühl, N., & Hirschl, S. (2023). Machine learning operations (MLOps): Overview, definition, and architecture. *IEEE Access*, 11, 31866–31879. <https://doi.org/10.1109/ACCESS.2023.3262138>

Mitchell, M., Wu, S., Zaldivar, A., Barnes, P., Vasserman, L., Hutchinson, B., Spitzer, E., Raji, I. D., & Gebru, T. (2019). Model cards for model reporting. In *Proceedings of the Conference on Fairness, Accountability, and Transparency* (pp. 220–229). <https://doi.org/10.1145/3287560.3287596>

Papadakis, G., Skoutas, D., Thanos, E., & Palpanas, T. (2020). Blocking and filtering techniques for entity resolution: A survey. *ACM Computing Surveys*, 53(2), article 31. <https://doi.org/10.1145/3377455>

Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., et al. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine Learning Research*, 12, 2825–2830.

Sculley, D., Holt, G., Golovin, D., Davydov, E., Phillips, T., Ebner, D., et al. (2015). Hidden technical debt in machine learning systems. In *Advances in Neural Information Processing Systems 28* (pp. 2503–2511).

Tasneem, A., Aberle, L., Ananth, H., Chakraborty, S., Chiswell, K., McCourt, B. J., & Pietrobon, R. (2012). The database for aggregate analysis of ClinicalTrials.gov (AACT) and subsequent regrouping by clinical specialty. *PLoS ONE*, 7(3), e33677. <https://doi.org/10.1371/journal.pone.0033677>

W3C. (2018). *Web Content Accessibility Guidelines (WCAG) 2.1*. World Wide Web Consortium. <https://www.w3.org/TR/WCAG21/>

Winkler, W. E. (1990). String comparator metrics and enhanced decision rules in the Fellegi-Sunter model of record linkage. In *Proceedings of the Section on Survey Research Methods*. American Statistical Association.

Yurdakul, B., & Naranjo, J. (2020). Statistical properties of the population stability index. *Journal of Risk Model Validation*, 14(4), 89–100. <https://doi.org/10.21314/JRMV.2020.227>

Zaharia, M., Chen, A., Davidson, A., Ghodsi, A., Hong, S. A., Konwinski, A., et al. (2018). Accelerating the machine learning lifecycle with MLflow. *IEEE Data Engineering Bulletin*, 41(4), 39–45.

Zarin, D. A., Tse, T., Williams, R. J., Califf, R. M., & Ide, N. C. (2011). The ClinicalTrials.gov results database — Update and key issues. *New England Journal of Medicine*, 364(9), 852–860. <https://doi.org/10.1056/NEJMsa1012065>

## Appendices

### Appendix A. How to reproduce the results

With Docker, the demonstration on 25 trials:

```bash
docker build -t siteforge .
docker run --rm -p 8000:8000 siteforge     # open http://localhost:8000
```

With the full cohort, from a clone of the repository:

```bash
uv sync
curl -L -O https://github.com/dnarram/evolve-data-science-project/releases/download/entrega-03/studies.jsonl.gz
uv run python scripts/prepare_cohort.py studies.jsonl.gz
uv run siteforge serve
```

The repository's [README](../../README.md) details each step and each check.

### Appendix B. Where everything is

| What | Where |
|---|---|
| The product's code | `src/siteforge/` |
| Automated tests | `tests/` |
| Design decisions, with their date and reason | [`docs/plan/decisions.md`](../plan/decisions.md) |
| The model's selection, training and evaluation | [`reports/model_selection.md`](../../reports/model_selection.md), [`reports/training.md`](../../reports/training.md), [`reports/er_evaluation.md`](../../reports/er_evaluation.md) |
| Choice of the clustering and post-evaluation analysis | [`reports/clustering_selection.md`](../../reports/clustering_selection.md), [`reports/er_post_evaluation.md`](../../reports/er_post_evaluation.md) |
| Model card | [`docs/model_card.md`](../model_card.md) |
| Data quality | [`reports/eda_data_quality.md`](../../reports/eda_data_quality.md) |
| Maturity diagnosis, item by item | [`docs/plan/rubric-checklist.md`](../plan/rubric-checklist.md) |
| The project's intermediate documents | [Proposal](01_product_ideas.md), [data](02_data_and_preparation.md), [model](03_machine_learning.md), [design](04_frontend_design_ux.md) and [final summary](05_final_project.md) |

### Appendix C. Glossary and acronyms

**Domain terms**

- **Site.** The hospital or institute where a trial runs. The registry calls it a facility.
- **Indication.** The disease a trial studies; here, a term of the MeSH vocabulary.
- **Sponsor.** The organization responsible for a trial.
- **Feasibility.** The prior study of whether a trial can be run, and where.
- **Sponsor placeholder.** A generic text, such as "Research Site", that some sponsors write in place of the site's name.

**Method terms**

- **Positive pair.** Two names that refer to the same site.
- **Precision.** Of the pairs the system joins, the share that is correct.
- **Recall.** Of the pairs that should be joined, the share the system joins.
- **F1.** The harmonic mean of precision and recall.
- **Blocking.** The selection of the pairs that are compared.
- **Out of fold.** Said of a prediction made by a model on data it did not see when fitted, inside a cross-validation.
- **Average linkage.** A clustering that joins two groups only if they resemble each other as a whole.
- **Guard.** In version 1, the rule that prevented a weak link from joining two large groups.
- **Strict threshold.** The score from which nearly every pair is of the same site; for this model, 0.60.
- **End to end.** Measured after every step, on what the user sees.
- **Signal, mark and caution.** A signal is a computed property of a site; a mark is how the application shows it; a caution is a fixed notice of the pages.

**Engineering terms**

- **Fingerprint.** A cryptographic digest of a file's content, which changes if the file changes.
- **Manifest.** A versioned file that describes some data without holding them: their date, their counts and their fingerprint.
- **Contract.** The list of columns, types and allowed values of a table.
- **Bronze, Silver, Gold.** The three data layers: as they arrive, typed, and ready for modelling.
- **Model registry.** The store where the model's versions are kept, and which one is in use.

**Acronyms**

- **AACT.** Aggregate Analysis of ClinicalTrials.gov, the relational copy of the registry.
- **API.** Application programming interface.
- **CTTI.** Clinical Trials Transformation Initiative.
- **MeSH.** Medical Subject Headings, the medical vocabulary of the U.S. National Library of Medicine.
- **MLOps.** The engineering practices for putting and keeping machine learning systems in use.
- **NCT.** A trial's identifier in the registry.

### Appendix D. Planning and technologies

**Calendar.** The initial proposal, with three product ideas, is of August 2026. Development was concentrated in December 2026 and followed this order, which is also that of the dependencies between the parts:

| Stage | What was done | Intermediate document |
|---|---|---|
| Data | Extraction, quality analysis, tables and the sample to annotate | Data and preparation |
| Annotation | An assisted proposal, reviewed and accepted by the author, in two rounds, and the split by site | — |
| Model | Blocking, similarities, selection, training and the single evaluation | Machine learning |
| Version 2 | Choice of the clustering and signals of uncertainty | Front-end design |
| Product | Application, image, observability and preparation of the publication | Final summary |

*Table 19. Stages of development.*

Each stage was divided into phases with runnable acceptance criteria, and each change entered the main branch through a pull request reviewed by continuous integration.

**Technologies.** In each case the simplest option that allowed measuring and reproducing was chosen:

| Need | Choice | Reason |
|---|---|---|
| Language and dependencies | `Python 3.12` with `uv` | Pinned versions and an environment reproducible with one command |
| Extraction | `httpx` against the registry's API | No account and no database |
| Tables | `pandas`, Parquet files and contracts with `pandera` | Small data: no database server is needed |
| Similarities | `rapidfuzz` | Fast, well-known implementations |
| Model | `scikit-learn` | Simple, well-documented models |
| Tracking and model registry | `MLflow` with a local file | Enough for a single author |
| Application | `FastAPI` with `Jinja2` templates, no JavaScript | One service for pages and API |
| Packaging | Docker | An image that builds and checks itself |
| Quality | `ruff`, `mypy`, `pytest` and GitHub Actions | An automated check on every change |

*Table 20. Technologies and the reason for each choice.*

### Appendix E. MLOps maturity diagnosis

The programme diagnoses projects with an MLOps maturity rubric, in which an item counts if it is met and can be verified in the repository. Three of its dimensions apply: the professional base, the model lifecycle and observability, with 72 items. Operation does not apply, because nothing is deployed or scheduled, nor does the dimension on language models, because the project uses none.

Besides the author's count, an independent review of the repository was made, item by item, and a clean clone on Linux followed the README's instructions. The review gave 69 items as met and one as doubtful, which was corrected afterwards. The author's count is 70 of 72; it is not the official diagnosis, which is the evaluator's. The two missing items are the publication of the package and of the image.

The [item-by-item detail](../plan/rubric-checklist.md) gives the evidence for each and what the review found.
