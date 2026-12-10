# M1-00 Repository Audit

## Objective

Verify repository, branch ownership, foundation contracts, dependencies,
baseline tests, and environment before Phase 1 implementation.

## Repository and Git

- Remote: `bieuhuongtran/Investment-Portfolio-Tracking-and-Price-Alert-Application`
- TV1 branch: `feature/portfolio`
- Tracking ref: `origin/feature/portfolio`
- Audited commit: `0fd6dd1c1c2cae47e04ed2ec7fe4e4a76c7d962f`
- Initial working tree: clean
- TV2 branch: `feature/market-alert`

The branch names and README ownership assignments identify
`feature/portfolio` as TV1 and `feature/market-alert` as TV2. No changes
were made on the TV2 branch.

## Phase 0 Foundation

- Data Contract v1.0: present and TV1/TV2 ownership is documented.
- API Contract v1.0: present.
- Transaction and portfolio ownership belongs to TV1.
- LatestPrices and alert ownership belongs to TV2.
- Existing modules are package initializers only.
- No implementation conflicts with the TV2 domain were identified.

## Environment

The existing Phase 0 evidence recorded Ubuntu 26.04.1, Python 3.12.16,
pytest 9.2.0, and a `cloud-portfolio` Conda environment.

On the current Windows development host:

- `python` resolves only to the Microsoft Store alias.
- No local virtual environment was found in the repository.
- WSL is not installed or configured.
- A real Python executable was not available on `PATH`.

No system-wide software installation or environment modification was performed.

## Baseline Test Evidence

The repository contains prior evidence from the target environment:

- Command: `python -m pytest tests/test_data_contract.py -v`
- Result: `7 passed`
- Execution time: `0.03 seconds`

This baseline test could not be rerun locally on Windows because no
usable Python runtime is available in the current shell.

## Scope Decision

Proceed with Phase 1 portfolio management on `feature/portfolio`.
Market data remains an adapter boundary, and TV2-owned modules are not
to be implemented or modified.
