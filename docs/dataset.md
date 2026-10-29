# Dataset Policy
- Status: accepted
- Date: 2026-10-29
- Audience: Entire team
- Scope: Data storage, sharing, and privacy rules. Not extraction or anonymization logic.
- Related files: [Architecture](architecture.md), [Anonymization module](modules/anonymize.md)

- Do not commit real CVs, client data, identifiers, or credentials.
- Keep original CVs only in `data/private/raw/`, which is ignored by Git.
- Use synthetic CVs or written permission before creating any shared dataset.
- Store annotation guidelines and dataset metadata in Git; store large files outside Git and document how collaborators can obtain them.
- Remove direct identifiers before moving a document to `data/private/anonymized/`.
- Store structured extraction output in `data/private/extracted/` and scoring output in `data/private/scores/`.
- Keep the original-to-anonymized filename mapping only in `data/private/audit/`.
- Review every staged file before committing with `git status` and `git diff --cached`.
