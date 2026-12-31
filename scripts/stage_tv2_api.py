"""Gom code cần cho Lambda TV2 vào .build/tv2api trước khi `sam build`."""
import shutil
from pathlib import Path

root = Path(__file__).resolve().parents[1]
target = root / ".build" / "tv2api"
shutil.rmtree(target, ignore_errors=True)
(target / "backend").mkdir(parents=True)
shutil.copy(root / "backend" / "__init__.py", target / "backend")
for package in ("alerts", "storage", "market_data"):
    shutil.copytree(root / "backend" / package, target / "backend" / package,
                    ignore=shutil.ignore_patterns("__pycache__"))
(target / "requirements.txt").write_text("# boto3 có sẵn trong Lambda runtime\n", encoding="utf-8")
print("Staged", target)
