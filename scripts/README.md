# Repository scripts

- `check-structure.ps1` checks known repository placement rules and prints a
  suggested correction for each detected issue. It does not move or delete
  files. It never reads `.env` or enumerates `data/private/` contents.
- `local/` contains PowerShell launchers for local development interfaces.

Run the structure checker from any PowerShell working directory:

```powershell
& "C:\path\to\cv-anonymizer\scripts\check-structure.ps1"
```
