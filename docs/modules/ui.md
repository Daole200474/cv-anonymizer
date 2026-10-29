# UI module

## Purpose

Provide the local FastAPI + Jinja2 candidate and recruiter interface.

## Five-screen flow

1. Home/role selection.
2. Candidate submission page.
3. Recruiter sign-in.
4. Recruiter job list and job creation.
5. Job detail and candidate submission review.

The UI stores only local runtime data and must not expose raw CVs or mapping files. Run instructions are in [`src/ui/README.md`](../../src/ui/README.md).
