"""Read evaluator inputs and write reports in the local data tree."""
import csv
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "configs/protocol.json"
RAYS = ROOT / "configs/rays.json"
ARCHIVE = ROOT / "examples/cpu-archive.csv"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def local(name, base=None):
    """Resolve a path and require it to stay in the local tree."""
    path = ((base or ROOT) / name).resolve()
    require(path.is_relative_to(ROOT), f"Đường dẫn nằm ngoài {ROOT.name}/ {name}")
    return path


def digest(path):
    """Hash the exact file bytes, including any BOM and line endings."""
    with path.open("rb") as f:
        return sha256(f.read()).hexdigest()


def read_json(path, *, strict=False):
    """Reject duplicate keys and nonfinite numbers in strict mode."""
    def finite(value):
        require(isfinite(float(value)), f"Số không hữu hạn trong {path.name}")
        return float(value)

    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), f"Trùng khóa JSON trong {path.name}")
        return result

    with path.open(encoding="utf-8-sig") as f:
        if strict:
            return json.load(
                f,
                object_pairs_hook=unique,
                parse_float=finite,
                parse_constant=finite,
            )
        return json.load(f)


def write_json(path, data):
    """Keep JSON key order and reject NaN and infinity."""
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def read_csv(path, required=()):
    """Check column names and row widths before returning text rows."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        keys = reader.fieldnames or []
        require(keys and len(keys) == len(set(keys)), f"Thiếu hoặc trùng tên cột ở {path.name}")
        missing = set(required) - set(keys)
        require(not missing, f"{path.name} thiếu cột {sorted(missing)}")
        rows = list(reader)
        require(rows, f"{path.name} chưa có dữ liệu")
        for i, row in enumerate(rows, 2):
            require(
                None not in row
                and None not in row.values(),
                f"{path.name} sai số cột dòng {i}",
            )
        return rows


def write_csv(path, rows):
    """Write nonempty tables in first-row key order with a UTF-8 BOM."""
    if rows:
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def number(value):
    """Parse a finite float without treating a blank field as zero."""
    x = float(value)
    require(isfinite(x), f"Giá trị không hữu hạn {value}")
    return x
