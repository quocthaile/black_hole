"""Chấm CSV tại cùng λ. Ngoài ba đoạn cơ sở, cần một giao thức sự kiện riêng."""
import numpy as np
from .files import require, number
from .reference import STATE, XYZ, geometry, turning, delta, exact, stability

COLUMNS = ["case", "lambda", *STATE, "accepted", "rejected", "rhs", "reason", "object"]


def compare(variant, rows, points, limits):
    require(variant in {"B2", "B3"}, "Cần chọn B2 hoặc B3")
    expected = [p["case"] for p in points]
    require([r["case"] for r in rows] == expected, "Thiếu, thừa hoặc sai thứ tự các mốc tia")
    details, summary = [], []
    for name in dict.fromkeys(expected):
        ref = [p for p in points if p["case"] == name]
        data = [r for r in rows if r["case"] == name]
        times = np.array([p["lambda"] for p in ref])
        require(all(number(row["lambda"]) == t for row, t in zip(data, times)),
                f"{name} • lệch λ, cần xuất lại trên lưới chung")
        require([r["reason"] for r in data] == ["running"]*(len(data)-1)+["end"]
                and all(r["object"] in ("", "-1") for r in data),
                f"{name} • sai nhãn dừng hoặc vật thể trên đoạn cơ sở")
        counts = np.array([[int(r[c]) for c in ("accepted", "rejected", "rhs")] for r in data])
        require(np.all(counts[0] == 0) and np.all(np.diff(counts, axis=0) >= 0)
                and counts[-1, 0] > 0 and counts[-1, 2] >= counts[-1, 0] + counts[-1, 1]
                and (variant != "B2" or counts[-1, 1] == 0), f"{name} • sai bộ đếm tích lũy")
        q = np.array([[number(r[k]) for k in STATE] for r in data])
        x, u = geometry(q)
        x0 = np.array([[p[k] for k in XYZ] for p in ref])
        xyz_err = np.linalg.norm(x - x0, axis=1)
        angle_err = np.abs(turning(u) - np.array([p["angle_rad"] for p in ref]))
        analytic = exact(name, times)
        exact_err = None if analytic is None else delta(q, analytic).max(axis=1)
        inv, stats, ok = stability(q, limits)
        # So cả hướng đầu để một tia quay sai mặt phẳng không bị che bởi góc không dấu.
        qref = np.array([[p[k] for k in STATE] for p in ref])
        state_errors = delta(q, qref)
        initial_err = state_errors[0].max()
        passed = (ok and xyz_err.max() <= limits["xyz"] and angle_err.max() <= limits["angle"]
                  and initial_err <= limits["analytic"]
                  and (exact_err is None or exact_err.max() <= limits["analytic"]))
        summary.append(dict(variant=variant, case=name, max_xyz=xyz_err.max(),
                            max_angle=angle_err.max(), initial_state=initial_err,
                            max_exact=None if exact_err is None else exact_err.max(),
                            **stats, accepted=int(counts[-1, 0]), rejected=int(counts[-1, 1]),
                            rhs=int(counts[-1, 2]), passed=bool(passed)))
        for i, t in enumerate(times):
            row = {"variant": variant, "case": name, "lambda": t,
                   "xyz_error": xyz_err[i], "angle_error": angle_err[i],
                   "exact_error": None if exact_err is None else exact_err[i]}
            row.update(zip(["N", "E", "Lz", "L"], inv[i]))
            row.update(zip([k+"_error" for k in STATE], state_errors[i]))
            row.update(zip(["dN", "dE", "dLz", "dL"], inv[i] - inv[0]))
            details.append(row)
    return summary, details
