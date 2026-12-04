# Shared infrastructure

This package contains code used by more than one application module. Keep
module-specific business logic in its owning module.

`key_rotator.py` loads configured LLM API keys and rotates them after quota
errors. The recruiter UI, JD parser, and CV enrichment stages use this helper.
Set `LLM_ENV_ONLY=1` for evaluation runs that must use inherited environment
variables without searching for or loading any `.env` file.

`language_capabilities.py` supplies literal language aliases and functional-skill
vocabulary shared by JD extraction and scoring. Communication implies listening
and speaking, not reading/writing; reading alone does not imply communication.
It also assigns stable IDs to independent language-ability requirements so
scoring and UI display agree while preserving each threshold and priority.
