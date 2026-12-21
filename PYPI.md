# SiteForge

<img src="https://raw.githubusercontent.com/dnarram/evolve-data-science-project/main/docs/img/dnr.png" alt="DNR, the author's mark" width="140">

Which Spanish hospitals have taken part in clinical trials like yours, and in which
trials.

SiteForge reads a cohort of oncology trials from the public
[ClinicalTrials.gov](https://clinicaltrials.gov) registry. It works out which of the
registry's inconsistent facility names refer to the same site, with a pair classifier
trained on annotated names, and reports each site's recorded participation in an
indication with the trial identifiers behind every count. It is the final project of an MSc
in Data Science and AI.

Everything about the project is in its repository:
<https://github.com/dnarram/evolve-data-science-project>

## Install

```bash
pip install siteforge-trials
```

It needs Python 3.12. The distribution is named `siteforge-trials`; the import name and
the command are `siteforge`.

## What this package holds, and what it does not

- **It holds the code**: the extraction from the registry, the data pipeline, the name
  normalization and the pair classifier, the site resolution, and a web application with
  its page templates.
- **It holds no data.** No registry extract, no table, no annotation and no trained model
  are inside it; a test of the project lists the package's files to prove it.
- **To serve anything it needs tables and a model.** The repository builds them, from a
  committed sample of the registry or from the full cohort, with commands that check
  their result against a versioned record. See
  [Getting started](https://github.com/dnarram/evolve-data-science-project#getting-started).

## What works straight after installing

The name normalization and the similarities need no data:

```python
from siteforge.entity_resolution.normalize import normalize_name
from siteforge.entity_resolution.similarity import pair_features

a = normalize_name("Hosp. Univ. Vall d'Hebron; Servicio de Oncologia")
b = normalize_name("Vall d’Hebron University Hospital")
print(a)  # hospital universitario vall d'hebron
print(b)  # vall d'hebron university hospital
print(pair_features(a, b))  # token set, Jaro-Winkler, character trigrams: 0.928, 0.657, 0.778
```

The command line says what else there is:

```bash
siteforge --help
```

Its steps read the repository's files, so run them from a clone of it.

## The quickest way to see the product

A container image serves version 3 on a demonstration sample of 24 trials, and says so on
every page:

```bash
docker run --rm -p 127.0.0.1:8000:8000 dnarram/siteforge   # then open http://localhost:8000
```

Or try it online, on the full cohort: <https://siteforge-hjlf.onrender.com> (a free service; the first visit
waits about a minute).

The pages are in Spanish. The image can also be built from the repository alone.

## What it is not

It reports where a site has worked, not how well: the registry does not publish how many
patients each site enrolled. It is a list to verify against the registry and with each site,
not a selection of sites. The
[model card](https://github.com/dnarram/evolve-data-science-project/blob/main/docs/model_card.md)
gives the classifier's measured quality and its limits.

## Licence and data

The code is released under the MIT licence. The licence covers the code only.

The data the project works on come from ClinicalTrials.gov, a database of the U.S. National
Library of Medicine, and are used under its
[Terms and Conditions](https://clinicaltrials.gov/about-site/terms-conditions). This
package contains none of them.
