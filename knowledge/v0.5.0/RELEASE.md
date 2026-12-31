# Knowledge E01 0.5.0 — storage formats
This version supports three storage formats: SQLite (recommended for new bases), Markdown and native Google Docs. Format and storage location are independent choices. Existing sources retain their original format and permissions. A new format does not authorize a migration.
The normative module is e01.txt. storage.py is a local reference for the portable SQLite and Markdown contract. It creates and verifies new candidate files; it is not a network connector, does not overwrite provider originals, and cannot prove permanent writeback or permissions. test_storage.py uses only synthetic local fixtures. Native Google Docs retains its revision-guarded adapter. The capability checks in E01 are mandatory for both persistent reads and writes.
Run with Python 3.11+ and its SQLite library if available:
```sh
python -m unittest test_storage -q
python storage.py --help
```
No server or package installation is required by the portable reference itself. Runtime availability depends on the AI environment. If it cannot safely open or update a selected source, use a permitted read-only or manual transfer workflow.
