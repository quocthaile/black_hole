"""Nghiệm Schwarzschild độc lập. r_s = E0 = 1, T = ct/r_s, trục cực +z."""
import numpy as np
from scipy.integrate import solve_ivp

from .files import require

STATE = "T r theta phi dT dr dtheta dphi".split()
XYZ = ["x", "y", "z"]


def cartesian(ray):
    """Static observer, E0 = 1. Rescale only the transverse part of the local direction."""
    x = np.asarray(ray["origin"], dtype=np.float64)
    n = np.asarray(ray["direction"], dtype=np.float64)
    require(x.shape == n.shape == (3,) and np.isfinite([x, n]).all(), "Sai dữ liệu tia")
    r = np.linalg.norm(x)
    require(r > 1 and np.linalg.norm(n) > 0, "Phải có r > 1 và hướng khác 0")
    n = n / np.linalg.norm(n)
    er = x / r
    radial = np.dot(n, er) * er
    u = radial + (n - radial) / np.sqrt(1 - 1 / r)
    return x, u


def integrate(ray, grid, settings):
    """Tích phân (x, y, z, ux, uy, uz, T) bằng FP64, giữ L² của tia ban đầu."""
    x, u = cartesian(ray)
    angular = np.cross(x, u)
    l2 = angular @ angular

    def rhs(lam, y):
        p = y[:3]
        radius = np.linalg.norm(p)
        require(radius > 1, "Nghiệm tham chiếu đi ra ngoài miền r > 1")
        return np.concatenate((y[3:6], -1.5 * l2 * p / radius**5, [radius / (radius - 1)]))

    sol = solve_ivp(rhs, (0., grid[-1]), np.r_[x, u, 0.], method="DOP853",
                    t_eval=grid, **settings)
    require(sol.success and np.isfinite(sol.y).all() and sol.y.shape[1] == len(grid),
            "DOP853 không hoàn tất lưới kiểm tra")
    return sol.y.T


def to_spherical(y):
    x, y1, z, ux, uy, uz, T = y.T
    rho = np.hypot(x, y1)
    r = np.hypot(rho, z)
    require(np.all((r > 1) & (rho > 0)), "Không thể so trạng thái cầu trên trục cực hoặc r ≤ 1")
    dr = (x*ux + y1*uy + z*uz) / r
    dtheta = (z*dr / r - uz) / rho
    dphi = (x*uy - y1*ux) / rho**2
    return np.column_stack((T, r, np.arctan2(rho, z), np.unwrap(np.arctan2(y1, x)),
                            r/(r-1), dr, dtheta, dphi))


def geometry(q):
    """Khôi phục cả vị trí và tiếp tuyến từ tám biến do solver báo."""
    require(np.isfinite(q).all(), "Trạng thái không hữu hạn")
    return spatial_geometry(q[:, 1:])


def spatial_geometry(q):
    """r, theta, phi, dT, dr, dtheta, dphi. No accumulated T required."""
    r, th, ph, _, dr, dth, dph = q.T
    require(np.isfinite(q).all() and np.all((r > 1) & (th > 0) & (th < np.pi)),
            "Trạng thái không hữu hạn hoặc ngoài miền so sánh")
    s, c = np.sin(th), np.cos(th)
    a, b = np.cos(ph), np.sin(ph)
    er = np.array([s*a, s*b, c]).T
    et = np.array([c*a, c*b, -s]).T
    ep = np.array([-b, a, np.zeros(len(q))]).T
    velocity = dr[:, None]*er + (r*dth)[:, None]*et + (r*s*dph)[:, None]*ep
    return r[:, None]*er, velocity


def turning(v):
    require(np.all(np.linalg.norm(v, axis=1) > 0), "Tiếp tuyến bằng 0")
    return np.arctan2(np.linalg.norm(np.cross(v[0], v), axis=1), v @ v[0])


def invariants(q):
    return spatial_invariants(q[:, 1:])


def spatial_invariants(q):
    r, th, _, dT, dr, dth, dph = q.T
    f = (r - 1) / r
    a = dth**2 + (np.sin(th)*dph)**2
    return np.column_stack((-f*dT**2 + dr**2/f + r*r*a,
                            f*dT, (r*np.sin(th))**2*dph, r*r*np.sqrt(a)))


def exact(name, grid):
    z = np.zeros_like(grid)
    if name == "radial":
        r = 5 - grid
        return np.column_stack((grid + np.log(4/(4-grid)), r, z+np.pi/2, z,
                                r/(r-1), z-1, z, z))
    if name == "circle":
        omega = 2/np.sqrt(3.)
        return np.column_stack((3*grid, z+1.5, z+np.pi/2, omega*grid, z+3, z, z, z+omega))
    return None


def delta(q, ref):
    diff = q - ref
    diff[:, 3] = np.arctan2(np.sin(diff[:, 3]), np.cos(diff[:, 3]))
    return np.abs(diff)


def stability(q, limits):
    inv = invariants(q)
    drift = np.max(np.abs(inv - inv[0]), axis=0)
    stats = dict(abs_N0=abs(inv[0, 0]), abs_E0_minus_1=abs(inv[0, 1]-1),
                 max_N=np.abs(inv[:, 0]).max(), max_dN=drift[0], max_dE=drift[1],
                 max_dLz=drift[2], max_dL=drift[3])
    ok = (max(stats["abs_N0"], stats["abs_E0_minus_1"]) <= limits["initial"]
          and max(stats["max_N"], *drift[1:]) <= limits["invariant"])
    return inv, stats, bool(ok)


def reference(rays, protocol):
    """Dùng lưới dày cho tự kiểm tra và lưới chung thưa hơn để xuất."""
    require([r["case"] for r in rays] == ["radial", "circle", "inclined"],
            "Bản thử dành cho ba tia cơ sở theo thứ tự radial, circle, inclined")
    limits = protocol["limits"]
    summary, points = [], []
    for ray in rays:
        name = ray["case"]
        n, k = ray["samples"], ray["checkpoints"]
        require(ray["end"] > 0 and n >= k >= 2 and (n-1) % (k-1) == 0, "Lưới λ không hợp lệ")
        grid = np.linspace(0., ray["end"], n)
        y = integrate(ray, grid, protocol["tight"])
        control = integrate(ray, grid, protocol["control"])
        control_err = np.linalg.norm(y[:, :3] - control[:, :3], axis=1)
        q = to_spherical(y)
        inv, stats, stable = stability(q, limits)
        angle = turning(y[:, 3:6])
        analytic = exact(name, grid)
        err = None if analytic is None else float(delta(q, analytic).max())
        passed = stable and control_err.max() <= limits["control_xyz"] and (
            err is None or err <= limits["analytic"])
        summary.append(dict(case=name, samples=n, checkpoints=k, max_control_xyz=control_err.max(),
                            max_exact=err, **stats, passed=bool(passed)))
        for j in range(0, n, (n-1)//(k-1)):
            row = {"case": name, "lambda": grid[j]}
            row.update(zip(STATE + XYZ + ["N", "E", "Lz", "L"], [*q[j], *y[j, :3], *inv[j]]))
            row.update(angle_rad=angle[j], control_xyz=control_err[j])
            points.append(row)
    return summary, points
