"""Compute the independent Schwarzschild reference in Cartesian form.

Lengths are in Schwarzschild radii (r_s = 1), T = ct/r_s and the
affine parameter lambda is scaled to initial energy E0 = 1. Angles
are in radians, with the polar axis along +z.
"""
import numpy as np
from scipy.integrate import solve_ivp

from .files import require

STATE = "T r theta phi dT dr dtheta dphi".split()
XYZ = ["x", "y", "z"]


def cartesian(ray):
    """Convert a static observer's local ray to Cartesian initial data.

    Parameters
    ----------
    ray : dict
        Finite three-vectors: origin in units of r_s and nonzero
        direction in the observer's local frame.

    Returns
    -------
    x : ndarray, shape (3,)
        Initial FP64 position in units of r_s.
    u : ndarray, shape (3,)
        FP64 spatial derivative with respect to lambda.

    Raises
    ------
    ValueError
        If the vectors are invalid or the origin is not at r > 1.

    Notes
    -----
    After normalizing the direction, leave its radial projection
    unchanged. Only the transverse component needs the factor
    1 / sqrt(1 - 1/r) to set the tangent scale for E0 = 1.
    """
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
    """Integrate a null geodesic at the requested affine checkpoints.

    Parameters
    ----------
    ray : dict
        Initial origin and direction as required by cartesian.
    grid : array_like, shape (N,)
        Increasing lambda values in the interval from zero to grid[-1].
    settings : dict
        DOP853 options, including rtol, atol and max_step.

    Returns
    -------
    ndarray, shape (N, 7)
        FP64 rows (x, y, z, ux, uy, uz, T) at the requested samples.

    Raises
    ------
    ValueError
        If the ray is invalid, an RHS evaluation reaches r <= 1, or
        the solver fails to return a complete finite solution.

    Notes
    -----
    The initial cross product fixes L² for the entire solve. DOP853
    chooses its own internal steps; t_eval specifies output points,
    not a step schedule. Coordinate time T starts at zero and evolves
    with lambda, the independent variable.
    """
    x, u = cartesian(ray)
    angular = np.cross(x, u)
    l2 = angular @ angular

    def rhs(lam, y):
        p = y[:3]
        radius = np.linalg.norm(p)
        require(radius > 1, "Nghiệm tham chiếu đi ra ngoài miền r > 1")
        # For E0 = 1 the time component is dT/dlambda = 1/f.
        return np.concatenate((y[3:6], -1.5 * l2 * p / radius**5, [radius / (radius - 1)]))

    sol = solve_ivp(
        rhs,
        (0., grid[-1]),
        np.r_[x, u, 0.],
        method="DOP853",
        t_eval=grid,
        **settings,
    )
    require(
        sol.success
        and np.isfinite(sol.y).all()
        and sol.y.shape[1] == len(grid),
        "DOP853 không hoàn tất lưới kiểm tra",
    )
    return sol.y.T


def to_spherical(y):
    """Project Cartesian samples onto the spherical comparison state.

    Parameters
    ----------
    y : ndarray, shape (N, 7)
        Ordered Cartesian FP64 rows from integrate.

    Returns
    -------
    ndarray, shape (N, 8)
        Columns T, r, theta, phi, dT, dr, dtheta, dphi. Derivatives
        are with respect to lambda, not coordinate time.

    Raises
    ------
    ValueError
        If r <= 1 or a sample lies on the polar axis, where azimuth
        and its derivative are undefined.

    Notes
    -----
    Unwrap azimuth along the sample axis to follow a continuous
    trajectory through the atan2 branch cut. For E0 = 1, dT follows
    from r alone; it is not a finite difference of sampled T.
    """
    x, y1, z, ux, uy, uz, T = y.T
    rho = np.hypot(x, y1)
    r = np.hypot(rho, z)
    require(np.all((r > 1) & (rho > 0)), "Không thể so trạng thái cầu trên trục cực hoặc r ≤ 1")
    dr = (x * ux + y1 * uy + z * uz) / r
    dtheta = (z * dr / r - uz) / rho
    dphi = (x * uy - y1 * ux) / rho**2
    return np.column_stack(
        (
            T,
            r,
            np.arctan2(rho, z),
            np.unwrap(np.arctan2(y1, x)),
            r / (r - 1),
            dr,
            dtheta,
            dphi,
        )
    )


def geometry(q):
    """Recover Cartesian positions and tangents from (N, 8) states."""
    require(np.isfinite(q).all(), "Trạng thái không hữu hạn")
    return spatial_geometry(q[:, 1:])


def spatial_geometry(q):
    """Reconstruct Cartesian geometry without accumulated time.

    Parameters
    ----------
    q : ndarray, shape (N, 7)
        Spherical rows (r, theta, phi, dT, dr, dtheta, dphi).
        The B0 trace supplies dT but does not record T.

    Returns
    -------
    position : ndarray, shape (N, 3)
        Cartesian positions in units of r_s.
    velocity : ndarray, shape (N, 3)
        Cartesian tangents per unit affine parameter.

    Raises
    ------
    ValueError
        For nonfinite rows, r <= 1 or theta outside (0, pi).
    """
    r, th, ph, _, dr, dth, dph = q.T
    require(
        np.isfinite(q).all()
        and np.all((r > 1) & (th > 0) & (th < np.pi)),
        "Trạng thái không hữu hạn hoặc ngoài miền so sánh",
    )
    s, c = np.sin(th), np.cos(th)
    a, b = np.cos(ph), np.sin(ph)
    er = np.array([s * a, s * b, c]).T
    et = np.array([c * a, c * b, -s]).T
    ep = np.array([-b, a, np.zeros(len(q))]).T
    # Angular rates need the spherical scale factors r and r sin(theta).
    velocity = dr[:, None] * er + (r * dth)[:, None] * et + (r * s * dph)[:, None] * ep
    return r[:, None] * er, velocity


def turning(v):
    """Return unsigned angles in radians from the first tangent.

    Each row of v is a nonzero Cartesian tangent. The cross product
    and dot product share the same scale, so atan2 needs no explicit
    normalization. This is a finite-segment angle, not an asymptotic
    deflection.
    """
    require(np.all(np.linalg.norm(v, axis=1) > 0), "Tiếp tuyến bằng 0")
    return np.arctan2(np.linalg.norm(np.cross(v[0], v), axis=1), v @ v[0])


def invariants(q):
    """Return N, E, Lz and L without using accumulated time T."""
    return spatial_invariants(q[:, 1:])


def spatial_invariants(q):
    """Evaluate the null constraint and three conserved quantities.

    Parameters
    ----------
    q : ndarray, shape (N, 7)
        Spherical rows as in spatial_geometry, with r > 1.

    Returns
    -------
    ndarray, shape (N, 4)
        Null residual N, energy E, signed axial angular momentum Lz
        and angular momentum magnitude L, in that order.

    Notes
    -----
    With f = 1 - 1/r and a the squared angular speed, the spatial
    metric contributes dr²/f + r² a. Subtract f dT² to obtain N.
    Use the supplied dT rather than assuming unit energy.
    """
    r, th, _, dT, dr, dth, dph = q.T
    f = (r - 1) / r
    a = dth**2 + (np.sin(th) * dph)**2
    return np.column_stack(
        (
            -f * dT**2 + dr**2 / f + r * r * a,
            f * dT,
            (r * np.sin(th))**2 * dph,
            r * r * np.sqrt(a),
        )
    )


def exact(name, grid):
    """Return analytic spherical states for radial or circular rays.

    The radial solution starts at r = 5 and the circular solution at
    r = 1.5. Both use T = 0 at lambda = 0. Return None when there is
    no analytic control for the requested case.
    """
    z = np.zeros_like(grid)
    if name == "radial":
        r = 5 - grid
        return np.column_stack(
            (grid + np.log(4 / (4 - grid)), r, z + np.pi / 2, z, r / (r - 1), z - 1, z, z)
        )
    if name == "circle":
        omega = 2 / np.sqrt(3.)
        return np.column_stack(
            (3 * grid, z + 1.5, z + np.pi / 2, omega * grid, z + 3, z, z, z + omega)
        )
    return None


def delta(q, ref):
    """Take absolute state errors using the shortest azimuth gap."""
    diff = q - ref
    diff[:, 3] = np.arctan2(np.sin(diff[:, 3]), np.cos(diff[:, 3]))
    return np.abs(diff)


def stability(q, limits):
    """Test initial normalization and invariant drift separately.

    Parameters
    ----------
    q : ndarray, shape (N, 8)
        Ordered spherical samples starting at lambda = 0.
    limits : dict
        Initial and trajectory thresholds from the protocol.

    Returns
    -------
    inv : ndarray, shape (N, 4)
        Columns N, E, Lz, L.
    stats : dict
        Initial residuals, maximum absolute N and peak absolute
        changes relative to the first sample.
    passed : bool
        The initial gate checks |N0| and |E0 - 1|. The trajectory
        gate uses |N| itself and the drifts of E, Lz and L; the
        reported drift of N is not an additional gate.
    """
    inv = invariants(q)
    drift = np.max(np.abs(inv - inv[0]), axis=0)
    stats = dict(
        abs_N0=abs(inv[0, 0]),
        abs_E0_minus_1=abs(inv[0, 1] - 1),
        max_N=np.abs(inv[:, 0]).max(),
        max_dN=drift[0],
        max_dE=drift[1],
        max_dLz=drift[2],
        max_dL=drift[3],
    )
    ok = (
        max(stats["abs_N0"], stats["abs_E0_minus_1"]) <= limits["initial"]
        and max(stats["max_N"], *drift[1:]) <= limits["invariant"]
    )
    return inv, stats, bool(ok)


def reference(rays, protocol):
    """Check the dense reference grid and export common checkpoints.

    Parameters
    ----------
    rays : list of dict
        Radial, circular and inclined cases in protocol order. Each
        entry sets the endpoint, sample count and checkpoint count.
    protocol : dict
        Solver settings for tight and control runs and pass limits.

    Returns
    -------
    summary : list of dict
        Per-ray maxima and pass decisions on the full sample grid.
    points : list of dict
        Ordered tight-solution states, positions, invariants, turning
        angles and control differences on the export grid.

    Raises
    ------
    ValueError
        For invalid case order, incompatible grids or invalid
        trajectories. A threshold failure is reported in summary.

    Notes
    -----
    The two FP64 solves measure sensitivity to solver settings, not
    an absolute error bound. The analytic rays also test all eight
    spherical components. An integer stride retains both endpoints
    without interpolating the reference a second time.
    """
    require(
        [r["case"] for r in rays] == ["radial", "circle", "inclined"],
        "Bản thử dành cho ba tia cơ sở theo thứ tự radial, circle, inclined",
    )
    limits = protocol["limits"]
    summary, points = [], []
    for ray in rays:
        name = ray["case"]
        n, k = ray["samples"], ray["checkpoints"]
        require(
            ray["end"] > 0
            and n >= k >= 2
            and (n - 1) % (k - 1) == 0,
            "Lưới λ không hợp lệ",
        )
        grid = np.linspace(0., ray["end"], n)
        y = integrate(ray, grid, protocol["tight"])
        control = integrate(ray, grid, protocol["control"])
        control_err = np.linalg.norm(y[:, :3] - control[:, :3], axis=1)
        q = to_spherical(y)
        inv, stats, stable = stability(q, limits)
        angle = turning(y[:, 3:6])
        analytic = exact(name, grid)
        err = None if analytic is None else float(delta(q, analytic).max())
        passed = (
            stable
            and control_err.max() <= limits["control_xyz"]
            and (err is None or err <= limits["analytic"])
        )
        summary.append(
            dict(
                case=name,
                samples=n,
                checkpoints=k,
                max_control_xyz=control_err.max(),
                max_exact=err,
                **stats,
                passed=bool(passed),
            )
        )
        for j in range(0, n, (n - 1) // (k - 1)):
            row = {"case": name, "lambda": grid[j]}
            row.update(zip(STATE + XYZ + ["N", "E", "Lz", "L"], [*q[j], *y[j, :3], *inv[j]]))
            row.update(angle_rad=angle[j], control_xyz=control_err[j])
            points.append(row)
    return summary, points
