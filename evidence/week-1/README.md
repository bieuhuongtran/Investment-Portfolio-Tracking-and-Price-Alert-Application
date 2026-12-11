# Week 1 Evidence

This folder contains the Week 1 progress report, feature-to-source traceability,
test and compilation output, repository history, technical audit, and known
limitations.

## Review order

1. Read `WEEK_1_PROGRESS.md` for scope, ownership, and outcome.
2. Use `REQUIREMENTS_TRACEABILITY.md` to follow each claim to source and tests.
3. Inspect `PYTEST_RESULTS.txt`, `COMPILE_RESULTS.txt`, and
   `PIP_CHECK_RESULTS.txt` for captured local command output and exit codes.
4. Read `TECHNICAL_AUDIT.md` and `KNOWN_LIMITATIONS.md` for tested behavior,
   incomplete integrations, and open risks.
5. Check `GIT_HISTORY.txt` for the real branch and commit history snapshot.

The latest run used Windows, Python 3.12.10, the project `.venv`, and pinned
dependencies from `requirements.lock.txt`. Unit tests use local fakes and
deterministic synthetic data. No AWS deployment or real TV2 integration was
performed. The suite has 97 passing tests, including local API handler
regressions; this is not a live API Gateway test.

Public repository: <https://github.com/bieuhuongtran/Investment-Portfolio-Tracking-and-Price-Alert-Application>

Development branch: <https://github.com/bieuhuongtran/Investment-Portfolio-Tracking-and-Price-Alert-Application/tree/feature/portfolio>

Evidence directory: <https://github.com/bieuhuongtran/Investment-Portfolio-Tracking-and-Price-Alert-Application/tree/feature/portfolio/evidence/week-1>
