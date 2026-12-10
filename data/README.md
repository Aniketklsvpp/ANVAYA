# ANVAYA Data & Fixtures

Versioned rule datasets and synthetic hospital demonstration fixtures used across development and automated tests (zero real PHI):

- **Deterministic Safety Ruleset ([`safety_rules.json`](safety_rules.json)):** Versioned clinical red-flag phrases, distress keywords, human-handoff triggers, and severity classifications shared across English, Hindi, Kannada, Hinglish, and Kanglish evaluations independently of any LLM.
- **Database Seed Data ([`backend/app/seed.py`](../backend/app/seed.py)):** Repeatable synthetic seeding for `Anvaya Multispecialty Hospital` (`anvaya-blr`), branches, departments, doctors, appointment slots, synthetic returning/provisional patient profiles, approved and unapproved `knowledge_documents`, and mock HIS queue/billing/report fixtures.
