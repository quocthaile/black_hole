"""I/O cục bộ. Đường dẫn được tính từ r0/ ngay cả khi gọi ở gốc repo."""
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


def local(name, base=ROOT):
    path = (base / name).resolve()
    require(path.is_relative_to(ROOT), f"Đường dẫn nằm ngoài r0/ {name}")
    return path


def digest(path):
    with path.open("rb") as f:
        return sha256(f.read()).hexdigest()


def read_json(path):
    with path.open(encoding="utf-8-sig") as f:
        return json.load(f)


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8")


def read_csv(path, required=()):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        keys = reader.fieldnames or []
        require(keys and len(keys) == len(set(keys)), f"Thiếu hoặc trùng tên cột ở {path.name}")
        missing = set(required) - set(keys)
        require(not missing, f"{path.name} thiếu cột {sorted(missing)}")
        rows = list(reader)
        require(rows, f"{path.name} chưa có dữ liệu")
        for i, row in enumerate(rows, 2):
            require(None not in row and None not in row.values(), f"{path.name} sai số cột dòng {i}")
        return rows


def write_csv(path, rows):
    if rows:
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def number(value):
    x = float(value)
    require(isfinite(x), f"Giá trị không hữu hạn {value}")
    return x
