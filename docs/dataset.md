# Dataset Policy

- Do not commit real CVs, client data, identifiers, or credentials.
- Keep original CVs only in `data/raw/`, which is ignored by Git.
- Use synthetic CVs or written permission before creating any shared dataset.
- Store annotation guidelines and dataset metadata in Git; store large files outside Git and document how collaborators can obtain them.
- Remove direct identifiers before moving a document to `data/anonymized/` or `data/labeled/`.
- Review every staged file before committing with `git status` and `git diff --cached`.
