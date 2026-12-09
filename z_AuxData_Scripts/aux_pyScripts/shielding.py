import math
import numpy as np
from scipy.interpolate import RegularGridInterpolator
from scipy.optimize import brentq

# ---- model parameters (edit these for your site) ----
ALPHA = 80.0                # default slope angle (degrees)
LH = 1.0                    # default horizontal hillslope length (m)
LAMBDA = 160.0              # nominal attenuation length (g/cm^2)
LAMBDA_UNI = 1.3 * LAMBDA   # attenuation length for unidirectional radiation
M = 2.3                     # exponent of intensity function
DENSITY = 1.7               # rock density (g/cm^3)

# Gauss-Legendre nodes on [-1, 1]
_NODES, _WEIGHTS = np.polynomial.legendre.leggauss(128)


def _gl(a, b):
    """Gauss-Legendre nodes/weights mapped to [a, b] (a, b broadcastable arrays)."""
    a = np.asarray(a)[..., None]
    b = np.asarray(b)[..., None]
    t = 0.5 * (b - a) * _NODES + 0.5 * (b + a)
    w = 0.5 * (b - a) * _WEIGHTS
    return t, w


def depth_to_z(depth_norm):
    """Normalized depth rho*z/Lambda -> physical depth z (m)."""
    return np.asarray(depth_norm) * LAMBDA / DENSITY / 100.0


def z_to_depth(z_m):
    """Physical depth z (m) -> normalized depth rho*z/Lambda."""
    return np.asarray(z_m) * 100.0 * DENSITY / LAMBDA


def intensity(z, alpha, phi, theta):
    """IntensityFunction.m: normalized flux (integrand of Eq. 3)."""
    gamma = -np.arctan(np.cos(phi) * np.tan(alpha))
    s = np.sin(theta - gamma)
    z_arr = np.asarray(z, dtype=float)
    valid = s > 0.0
    safe_s = np.where(valid, s, 1.0)
    raw_d = DENSITY * z_arr * 100.0 * np.cos(gamma) / safe_s
    d = np.where(z_arr == 0.0, 0.0, np.where(valid, raw_d, np.inf))
    return (
        ((M + 1.0) / (2.0 * np.pi))
        * (np.sin(theta) ** M)
        * np.exp(-d / LAMBDA_UNI)
        * np.cos(theta)
    )


def skyline(x, z, alpha, phi, interior=True, lh=LH):
    """SkylineFunction.m: skyline elevation angle theta_0(phi), phi in [0, pi]."""
    if x == 0:
        return np.zeros_like(phi)
    th0 = np.zeros_like(phi)
    near = phi < np.pi / 2
    if interior:
        th0[near] = np.abs(np.arctan((x * np.tan(alpha) + z) * np.cos(phi[near]) / (2 * lh - x)))
    far = ~near
    th0[far] = np.abs(np.arctan(-np.tan(alpha) * np.cos(phi[far]) - (z / x) * np.cos(phi[far])))
    return th0


def S_point(x_norm, depth_norm, alpha_deg, interior=True, lh=LH):
    """Total shielding factor S at x/Lh = x_norm and rho*z/Lambda = depth_norm."""
    alpha = np.deg2rad(alpha_deg)
    z = float(depth_to_z(depth_norm))
    x = float(x_norm) * lh
    if x == 0:
        alpha, x = 0.0, 0.0
    total = 0.0
    for lo, hi in [(0.0, np.pi / 2), (np.pi / 2, np.pi)]:
        phi, wphi = _gl(lo, hi)
        th0 = skyline(x, z, alpha, phi, interior, lh)
        theta, wth = _gl(th0, np.full_like(th0, np.pi / 2))
        f = intensity(z, alpha, phi[:, None], theta)
        total += np.sum(wphi * np.sum(wth * f, axis=1))
    return 2.0 * total


def surface_shielding(angle_deg, x_norm=0.5, lh_m=LH, interior=True):
    """Shielding factor for a sample on the surface (depth 0) at x/Lh = x_norm."""
    return S_point(x_norm, 0.0, angle_deg, interior, lh_m)


def shielding_factor(angle_deg, depth_m, lh_m=LH, x_norm=0.5, relative=False, interior=True):
    """Shielding factor for a buried sample at depth_m (m)."""
    depth_norm = float(z_to_depth(depth_m))
    s_val = S_point(x_norm, depth_norm, angle_deg, interior, lh_m)
    if not relative:
        return s_val
    return s_val / S_point(0.0, depth_norm, 0.0, interior, lh_m)


def sample_shielding(
    angle_deg,
    lh_m,
    depth_m,
    x_norm=0.5,
    interior=True,
    density=None,
    lambda_0=None,
    max_depth_norm=40.0,
):
    """
    Compute shielding values for one sample given slope angle (deg),
    hillslope length lh_m (m), and vertical depth depth_m (m).
    """
    global DENSITY, LAMBDA, LAMBDA_UNI
    if density is not None:
        DENSITY = float(density)
    if lambda_0 is not None:
        LAMBDA = float(lambda_0)
        LAMBDA_UNI = 1.3 * LAMBDA

    depth_norm = float(z_to_depth(depth_m))
    s_raw = float(S_point(x_norm, depth_norm, angle_deg, interior=interior, lh=lh_m))
    s_flat = float(S_point(0.0, depth_norm, 0.0, interior=interior, lh=lh_m))
    s_rel = s_raw / s_flat if s_flat > 0.0 else np.nan
    s0 = float(S_point(x_norm, 0.0, angle_deg, interior=interior, lh=lh_m))

    target = 0.05 * s0
    upper = 3.0
    while S_point(x_norm, upper, angle_deg, interior=interior, lh=lh_m) > target and upper < max_depth_norm:
        upper *= 1.5

    if s0 > 0.0 and S_point(x_norm, upper, angle_deg, interior=interior, lh=lh_m) <= target:
        d05 = brentq(
            lambda dn: S_point(x_norm, dn, angle_deg, interior=interior, lh=lh_m) - target,
            0.0,
            upper,
            xtol=1e-6,
        )
        lam_ratio = d05 / 3.0
        lam_eff = LAMBDA * lam_ratio
    else:
        lam_ratio = np.nan
        lam_eff = np.nan

    return {
        "S": s_raw,
        "S_relative": s_rel,
        "S0": s0,
        "lambda_eff": lam_eff,
        "lambda_eff_ratio": lam_ratio,
        "depth_norm": depth_norm,
    }


if __name__ == "__main__":
    vals = sample_shielding(angle_deg=70.0, lh_m=1.0, depth_m=25.0)
    for k, v in vals.items():
        print(f"{k}: {v}")
