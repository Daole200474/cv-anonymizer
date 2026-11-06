# Safe synthetic samples

Files in this directory are deliberately synthetic and may be committed. They
must never contain a real candidate, employer, contact detail, credential, or
data copied from a real CV.

`synthetic_pii_eval.json` is the repeatable evaluation set for direct PII
detection. Run it from the repository root with:

```powershell
.\src\anonymize\.venv\Scripts\python.exe .\src\anonymize\scripts\evaluate_synthetic.py
```

The command prints aggregate and per-entity precision, recall, and F1. It does
not write runtime output or mappings.
