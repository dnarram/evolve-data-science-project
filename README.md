# Data Science / AI Project — MSc in Data Science & AI (Evolve Academy)

Repository for the incremental Data Science / AI project developed throughout the 2026 course.

**Author:** David Naranjo Ramírez
**Programme:** MSc in Data Science & AI — Evolve Academy
**Domain focus:** clinical research and pharmaceutical data

---

## About this project

The course project is built incrementally across several deliverables. It starts with product ideation — identifying real problems worth solving with data — and progressively moves towards data sourcing, modelling and a deployable product.

A note on language: coursework deliverables are submitted in Spanish, as required by the programme. English versions of each document are provided alongside them for reference.

---

## Deliverables

| # | Deliverable           | Status       | Submitted document (ES)              | English version               |
|---|-----------------------|--------------|--------------------------------------|-------------------------------|
| 1 | Initial product ideas | Submitted    |[`docs/entregas/01_ideas_producto.md`]|[`docs/en/01_product_ideas.md`]|
| 2 | Idea selection and    | Pending      | —                                    | —                             |
|   | data sources          |              | —                                    |                               |
| 3 | —                     | Pending      | —                                    | —                             |

---

## Deliverable 1 — Initial product ideas

Three data product proposals, all of them grounded in public, real and large-scale datasets within clinical research and pharmaceutical regulation.

| # | Idea               | Problem it addresses                                                                    |
|---|--------------------|-----------------------------------------------------------------------------------------|
| 1 | **SiteForge**      | Investigator site selection for clinical trials, driven by two decades of public trial  |   
|   |                    |registry history instead of self-reported feasibility questionnaires                     |
| 2 | **SentinelaPV**    | Detection and prioritisation of drug safety signals from spontaneous adverse event      |
|   |                    | reporting databases                                                                     |
| 3 | **LinguaSafe**     | Multilingual quality auditing of medicinal product information published across EU      |
|   |                    | official languages                                                                      |

Each proposal is assessed against four filters: a real decision with an identifiable owner, data as the core of the work rather than a decoration, public data availability at scale, and a explicit answer to the question *"can a general-purpose assistant already do this?"*.

---

## Repository structure

```
.
├── README.md
├── .gitignore
└── docs/
    ├── entregas/                  # Coursework deliverables (Spanish, as submitted)
    │   └── 01_ideas_producto.md
    └── en/                        # English versions
        └── 01_product_ideas.md
```

Data, notebook and source directories will be added as the project progresses.

---

## Tech stack (planned)

PostgreSQL · Python (pandas, scikit-learn) · Jupyter · Git

---

## Licence

Academic work. All content is original unless explicitly stated otherwise within each
document.
