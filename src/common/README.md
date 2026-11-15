# Shared infrastructure

This package contains code used by more than one application module. Keep
module-specific business logic in its owning module.

`key_rotator.py` loads configured LLM API keys and rotates them after quota
errors. The recruiter UI, JD parser, and CV enrichment stages use this helper.
