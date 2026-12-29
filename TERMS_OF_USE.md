# Terms of Use

> **Template.** These terms are a starting point for a deployment of this
> platform. Replace every bracketed field (`[OPERATOR]`, `[CONTACT]`,
> `[EFFECTIVE DATE]`, `[JURISDICTION]`) and adapt the text to your data and
> users. **This is not legal advice:** have the terms reviewed by your
> institution's legal or data-protection office before you publish them.

**Platform:** Studybase  
**Operator:** [OPERATOR]  
**Contact:** [CONTACT]  
**Effective Date:** [EFFECTIVE DATE]  
**Version:** 1.0

---

## 1. Acceptance of Terms

By accessing or using this platform you agree to be bound by these Terms of
Use. If you do not agree, you must immediately discontinue use of the
platform.

---

## 2. Data Ownership and Upload Rights

**2.1 Representation of Rights.**  
You represent and warrant that you are the lawful owner of, or hold all
necessary rights, licences, and permissions to upload, share, and make
available, every dataset and associated file you submit to this platform.

**2.2 Institutional Compliance.**  
If you are affiliated with a research institution or commercial entity, you
further represent that you have obtained all required institutional approvals
(including IRB / ethics board approval where applicable) prior to uploading
data.

**2.3 No Transfer of Ownership.**  
Uploading data to this platform does not transfer ownership of that data to
[OPERATOR]. You retain all rights in the data you upload, subject
to the licences you grant by submitting it.

**2.4 Platform Licence to Data.**  
By submitting data you grant [OPERATOR] a limited, non-exclusive,
worldwide licence to store, index, display, and serve your data solely for
the purpose of operating the platform and making it available to other
authorised users in accordance with your chosen sharing settings.

---

## 3. Prohibited Data

**3.1 Protected Health Information (PHI).**  
You must **not** upload any Protected Health Information as defined by the
U.S. Health Insurance Portability and Accountability Act (HIPAA), including
but not limited to:

- Patient names, dates of birth, addresses, or contact details;
- Medical record numbers, health-plan identifiers, or Social Security numbers;
- Any information that could reasonably be used to identify a specific
  individual's health condition, treatment, or payment history.

**3.2 Un-anonymised Human Genomic Data.**  
You must **not** upload raw or minimally-processed human genomic sequences,
whole-genome sequencing (WGS) data, whole-exome sequencing (WES) data, or
any other genomic data from which an individual's identity could plausibly be
inferred, unless:

- The data has been fully anonymised in compliance with applicable regulations
  (e.g., NIH Genomic Data Sharing Policy, GDPR pseudonymisation requirements);
- You have obtained written informed consent from each data subject
  specifically authorising the intended use and sharing; and
- Appropriate data-use agreements are in place.

**3.3 Other Prohibited Content.**  
You must not upload data that:

- Infringes any third-party intellectual-property rights;
- Contains malicious code, viruses, or any software intended to disrupt or
  damage systems;
- Violates any applicable law or regulation.

---

## 4. Data Schema Conformance

**4.1 Strict Schema Validation.**  
All datasets and metadata submitted to this platform are validated against the
platform's strict Pydantic data schemas at ingest time. Submissions that fail
schema validation will be rejected. It is your responsibility to ensure your
data conforms to the published schema specifications before submission.

**4.2 Schema Documentation.**  
Current schema specifications are documented in `docs/data-ingestion.md` and
published as JSON Schema (`docs/study_manifest.schema.json`, and
`GET /manifest/schema` on a running server). You are responsible for
reviewing and following the latest schema requirements.

**4.3 Curator Review.**  
Submissions that pass automated validation but are flagged for ontology
incompleteness or data-quality concerns will be placed in a
`requires_curator_review` state. Curators may contact you for clarification or
may reject submissions that cannot be adequately remediated.

---

## 5. Acceptable Use

You agree not to:

- Attempt to reverse-engineer, decompile, or disassemble any component of
  the platform;
- Circumvent or disable any authentication, access control, or security
  mechanism;
- Use the platform in any manner that could impair its availability or
  performance for other users;
- Scrape, harvest, or systematically download data beyond what is necessary
  for your authorised research purpose;
- Misrepresent your identity or institutional affiliation.

---

## 6. Disclaimer of Warranties and Limitation of Liability

THE PLATFORM IS PROVIDED "AS IS" AND "AS AVAILABLE" WITHOUT WARRANTY OF ANY
KIND. TO THE FULLEST EXTENT PERMITTED BY LAW, [OPERATOR]
EXPRESSLY DISCLAIM ALL WARRANTIES, EXPRESS OR IMPLIED, INCLUDING WARRANTIES
OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE, AND NON-INFRINGEMENT.

[OPERATOR] SHALL NOT BE LIABLE FOR:

- Any loss, corruption, or unintended disclosure of data;
- Any scientific conclusions, clinical interpretations, or research outcomes
  derived from data processed or visualised by the platform;
- Any indirect, incidental, special, consequential, or punitive damages
  arising from your use of the platform.

Users assume full responsibility for independently validating all results
before relying on them for any scientific, clinical, or commercial purpose.

---

## 7. Changes to These Terms

[OPERATOR] reserve the right to modify these Terms of Use at any
time. Continued use of the platform after the effective date of any revision
constitutes acceptance of the revised terms.

---

## 8. Governing Law

These Terms of Use shall be governed by and construed in accordance with the
law of [JURISDICTION]. Any disputes shall be resolved in accordance with the
dispute-resolution procedures of [OPERATOR].

---

## 9. Contact

For questions about these Terms of Use, data governance, or to report a
compliance concern, contact [OPERATOR] at [CONTACT].
