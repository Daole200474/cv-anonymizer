# Local launch scripts

These PowerShell scripts start local development interfaces from the repository
root context:

- `run_viewer_local.ps1` starts the anonymized PDF viewer on port 8002.
- `run-evaluation-lab.ps1` starts the LLM evaluation lab, normally on port 8001.

Before starting the viewer, set `VIEWER_USERNAME`, `VIEWER_PASSWORD_HASH`,
and `VIEWER_SESSION_SECRET` in the local PowerShell environment. The launcher
never stores demo credentials in the repository.

The scripts resolve the repository root from their own location, so they can be
invoked from another working directory.
