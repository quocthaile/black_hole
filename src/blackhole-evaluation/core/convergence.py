"""Đối chứng DP5 bước cố định FP64 trên CPU, không phải số liệu B2 GPU."""
import math
import numpy as np
from scipy.integrate import RK45

from .reference import STATE, XYZ, geometry
from .files import require


def slope(q):
    # Hệ cầu 8 biến, độc lập với RHS Cartesian của DOP853.
    _, r, th, _, dT, dr, dth, dph = q
    s, c = math.sin(th), math.cos(th)
    require(r > 1 and abs(s) > 1e-14, "Bước DP5 ra khỏi miền chuẩn")
    f = 1 - 1/r
    d2T = -dT*dr/(r*r*f)
    d2r = (dr*dr/f - f*dT*dT)/(2*r*r) + r*f*(dth*dth + (s*dph)**2)
    d2th = -2*dr*dth/r + s*c*dph*dph
    d2ph = -2*(dr/r + c*dth/s)*dph
    return np.array([dT, dr, dth, dph, d2T, d2r, d2th, d2ph])


def sweep(points, limits):
    data = [p for p in points if p["case"] == "inclined"]
    require([p["lambda"] for p in data] == [i/2 for i in range(17)],
            "Phép quét dùng đúng 17 mốc từ 0 đến 8")
    target = np.array([[p[k] for k in XYZ] for p in data])
    q0 = np.array([data[0][k] for k in STATE])
    results = []
    for k in range(1, 10):
        h = 2.**(-k)
        y = q0.copy()
        samples = [y]
        slopes = np.empty((6, 8))
        for i in range(1, int(8/h)+1):
            for j in range(6):
                slopes[j] = slope(y + h*(RK45.A[j, :j] @ slopes[:j]))
            y = y + h*(RK45.B @ slopes)
            if i % (2**(k-1)) == 0:
                samples.append(y)
        xyz, _ = geometry(np.array(samples))
        err = float(np.linalg.norm(xyz-target, axis=1).max())
        p = None
        if results and min(err, results[-1]["max_xyz"]) > limits["control_xyz"]:
            p = math.log2(results[-1]["max_xyz"]/err)
        results.append(dict(h=h, steps=int(8/h), rhs=6*int(8/h), max_xyz=err, order=p))
    return results
