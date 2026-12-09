"""Cosmic-ray shielding and effective attenuation length model."""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np
from scipy.optimize import brentq

__all__ = [
    "ALPHA",
    "LH",
    "LAMBDA",
    "LAMBDA_UNI",
    "M",
    "DENSITY",
    "depth_to_z",
    "z_to_depth",
    "intensity",
    "skyline",
    "S_point",
    "surface_shielding",
    "shielding_factor",
    "sample_shielding",
    "shielding_batch",
]

# ---- default model parameters (override per call or edit here) ----
ALPHA = 80.0                # default slope angle (degrees)
LH = 1.0                    # default horizontal hillslope length (m)
LAMBDA = 160.0              # nominal attenuation length (g/cm^2)
LAMBDA_UNI = 1.3 * LAMBDA   # attenuation length for unidirectional radiation
M = 2.3                     # exponent of intensity function
DENSITY = 1.7               # rock density (g/cm^3)

# Gauss-Legendre nodes and weights on [-1, 1]
_NODES, _WEIGHTS = np.polynomial.legendre.leggauss(128)


def _gl(a: Any, b: Any) -> tuple[np.ndarray, np.ndarray]:
    """Gauss-Legendre nodes/weights mapped to [a, b] (a, b broadcastable arrays)."""
    a_arr = np.asarray(a)[..., None]
    b_arr = np.asarray(b)[..., None]
    t = 0.5 * (b_arr - a_arr) * _NODES + 0.5 * (b_arr + a_arr)
    w = 0.5 * (b_arr - a_arr) * _WEIGHTS
    return t, w


def depth_to_z(
    depth_norm: Any,
    density: float = DENSITY,
    lambda_0: float = LAMBDA,
) -> np.ndarray:
    """Normalized depth rho*z/Lambda -> physical depth z (m)."""
    return np.asarray(depth_norm) * lambda_0 / density / 100.0


def z_to_depth(
    z_m: Any,
    density: float = DENSITY,
    lambda_0: float = LAMBDA,
) -> np.ndarray:
    """Physical depth z (m) -> normalized depth rho*z/Lambda."""
    return np.asarray(z_m) * 100.0 * density / lambda_0


def intensity(
    z: Any,
    alpha: Any,
    phi: np.ndarray,
    theta: np.ndarray,
    density: float = DENSITY,
    lambda_uni: float = LAMBDA_UNI,
    m_exp: float = M,
) -> np.ndarray:
    """IntensityFunction.m: normalized flux (integrand of Eq. 3)."""
    gamma = -np.arctan(np.cos(phi) * np.tan(alpha))
    s = np.sin(theta - gamma)
    z_arr = np.asarray(z, dtype=float)
    valid = s > 0.0
    safe_s = np.where(valid, s, 1.0)
    raw_d = density * z_arr * 100.0 * np.cos(gamma) / safe_s
    d = np.where(z_arr == 0.0, 0.0, np.where(valid, raw_d, np.inf))
    return (
        ((m_exp + 1.0) / (2.0 * np.pi))
        * (np.sin(theta) ** m_exp)
        * np.exp(-d / lambda_uni)
        * np.cos(theta)
    )


def skyline(
    x: float,
    z: float,
    alpha: float,
    phi: np.ndarray,
    interior: bool = True,
    lh: float = LH,
) -> np.ndarray:
    """SkylineFunction.m: skyline elevation angle theta_0(phi), phi in [0, pi]."""
    if x == 0:
        return np.zeros_like(phi)
    th0 = np.zeros_like(phi)
    near = phi < np.pi / 2
    if interior:
        th0[near] = np.abs(
            np.arctan((x * np.tan(alpha) + z) * np.cos(phi[near]) / (2.0 * lh - x))
        )
    far = ~near
    th0[far] = np.abs(
        np.arctan(-np.tan(alpha) * np.cos(phi[far]) - (z / x) * np.cos(phi[far]))
    )
    return th0


def S_point(
    x_norm: float,
    depth_norm: float,
    alpha_deg: float,
    interior: bool = True,
    lh: float = LH,
    density: float = DENSITY,
    lambda_0: float = LAMBDA,
) -> float:
    """Total shielding factor S at x/Lh = x_norm and rho*z/Lambda = depth_norm."""
    lambda_uni = 1.3 * lambda_0
    alpha = np.deg2rad(alpha_deg)
    z = float(depth_to_z(depth_norm, density=density, lambda_0=lambda_0))
    x = float(x_norm) * lh
    if x == 0:
        alpha, x = 0.0, 0.0
    total = 0.0
    for lo, hi in [(0.0, np.pi / 2), (np.pi / 2, np.pi)]:
        phi, wphi = _gl(lo, hi)
        th0 = skyline(x, z, alpha, phi, interior, lh)
        theta, wth = _gl(th0, np.full_like(th0, np.pi / 2))
        f = intensity(z, alpha, phi[:, None], theta, density=density, lambda_uni=lambda_uni)
        total += float(np.sum(wphi * np.sum(wth * f, axis=1)))
    return 2.0 * total


def surface_shielding(
    angle_deg: float,
    x_norm: float = 0.5,
    lh_m: float = LH,
    interior: bool = True,
) -> float:
    """Shielding factor for a sample on the surface (depth 0) at x/Lh = x_norm."""
    return S_point(x_norm, 0.0, angle_deg, interior, lh_m)


def shielding_factor(
    angle_deg: float,
    depth_m: float,
    lh_m: float = LH,
    x_norm: float = 0.5,
    relative: bool = False,
    interior: bool = True,
) -> float:
    """Shielding factor for a buried sample at depth_m (m)."""
    depth_norm = float(z_to_depth(depth_m))
    s_val = S_point(x_norm, depth_norm, angle_deg, interior, lh_m)
    if not relative:
        return s_val
    return s_val / S_point(0.0, depth_norm, 0.0, interior, lh_m)


def _compute_s0_and_lameff(
    angle_deg: float,
    lh_m: float,
    x_norm: float,
    interior: bool = True,
    density: float = DENSITY,
    lambda_0: float = LAMBDA,
    max_depth_norm: float = 40.0,
) -> tuple[float, float, float]:
    s0 = float(
        S_point(
            x_norm,
            0.0,
            angle_deg,
            interior=interior,
            lh=lh_m,
            density=density,
            lambda_0=lambda_0,
        )
    )

    target = 0.05 * s0
    upper = 3.0
    while (
        S_point(
            x_norm,
            upper,
            angle_deg,
            interior=interior,
            lh=lh_m,
            density=density,
            lambda_0=lambda_0,
        )
        > target
        and upper < max_depth_norm
    ):
        upper *= 1.5

    if s0 > 0.0 and (
        S_point(
            x_norm,
            upper,
            angle_deg,
            interior=interior,
            lh=lh_m,
            density=density,
            lambda_0=lambda_0,
        )
        <= target
    ):
        d05 = brentq(
            lambda dn: S_point(
                x_norm,
                dn,
                angle_deg,
                interior=interior,
                lh=lh_m,
                density=density,
                lambda_0=lambda_0,
            )
            - target,
            0.0,
            upper,
            xtol=1e-6,
        )
        lam_ratio = d05 / 3.0
        lam_eff = lambda_0 * lam_ratio
    else:
        lam_ratio = np.nan
        lam_eff = np.nan

    return s0, lam_eff, lam_ratio


def sample_shielding(
    angle_deg: float,
    lh_m: float,
    depth_m: float,
    x_norm: float = 0.5,
    interior: bool = True,
    density: float | None = None,
    lambda_0: float | None = None,
    max_depth_norm: float = 40.0,
) -> dict[str, float]:
    """Compute shielding values for one sample."""
    dens = DENSITY if density is None else float(density)
    lam0 = LAMBDA if lambda_0 is None else float(lambda_0)

    depth_norm = float(z_to_depth(depth_m, density=dens, lambda_0=lam0))
    s_raw = float(
        S_point(x_norm, depth_norm, angle_deg, interior=interior, lh=lh_m, density=dens, lambda_0=lam0)
    )
    s_flat = float(
        S_point(0.0, depth_norm, 0.0, interior=interior, lh=lh_m, density=dens, lambda_0=lam0)
    )
    s_rel = s_raw / s_flat if s_flat > 0.0 else np.nan
    s0, lam_eff, lam_ratio = _compute_s0_and_lameff(
        angle_deg=angle_deg,
        lh_m=lh_m,
        x_norm=x_norm,
        interior=interior,
        density=dens,
        lambda_0=lam0,
        max_depth_norm=max_depth_norm,
    )

    return {
        "S": s_raw,
        "S_relative": s_rel,
        "S0": s0,
        "lambda_eff": lam_eff,
        "lambda_eff_ratio": lam_ratio,
        "depth_norm": depth_norm,
    }


def shielding_batch(
    lh_m: Sequence[float] | np.ndarray | float,
    depths: Sequence[float] | np.ndarray | float,
    norm_x: Sequence[float] | np.ndarray | float,
    angle_deg: float = ALPHA,
    interior: bool = True,
    density: float | None = None,
    lambda_0: float | None = None,
    max_depth_norm: float = 40.0,
) -> dict[str, list[float]]:
    """Return lists of `s0` and `lameff` for broadcasted `lh_m`, `depths`, and `norm_x`."""
    dens = DENSITY if density is None else float(density)
    lam0 = LAMBDA if lambda_0 is None else float(lambda_0)

    lh_arr, _depths_arr, x_arr = np.broadcast_arrays(
        np.asarray(lh_m, dtype=float),
        np.asarray(depths, dtype=float),
        np.asarray(norm_x, dtype=float),
    )

    s0_list: list[float] = []
    lameff_list: list[float] = []

    for lh_val, x_val in np.nditer([lh_arr, x_arr]):
        s0, lam_eff, _ = _compute_s0_and_lameff(
            angle_deg=angle_deg,
            lh_m=float(lh_val),
            x_norm=float(x_val),
            interior=interior,
            density=dens,
            lambda_0=lam0,
            max_depth_norm=max_depth_norm,
        )
        s0_list.append(s0)
        lameff_list.append(lam_eff)

    return s0_list, lameff_list

#
# if __name__ == "__main__":
#     out = shielding_batch(
#         lh_m=[1.0, 2.5, 5.0],
#         depths=[10.0, 25.0, 40.0],
#         norm_x=[0.2, 0.5, 0.8],
#         angle_deg=70.0,
#     )
#     print("s0:", out["s0"])
#     print("lameff:", out["lameff"])
