# Anonymization Rules

The anonymizer removes or replaces direct identifiers while retaining professional content used for screening.

| Category | Examples | Handling |
| --- | --- | --- |
| Personal name | Candidate and reference names | Redact or replace with a consistent placeholder. |
| Contact details | Email, phone number, personal URL | Redact or replace with a placeholder. |
| Government identifiers | CCCD/CMND, passport | Redact completely. |
| Sensitive profile details | Address, date of birth, gender, portrait, QR code | Redact. |

The current implementation and its validation rules are documented in `src/anonymize/`. Treat a failed validation as unsafe: do not send its output to later stages.
