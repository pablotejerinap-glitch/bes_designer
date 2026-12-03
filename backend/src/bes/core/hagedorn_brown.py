"""
Pérdida de carga en flujo multifásico vertical — método de Hagedorn y Brown.

Poettmann y Carpenter tratan a la mezcla gas-líquido como homogénea: las dos
fases suben a la misma velocidad y el «factor de fricción» absorbe todo lo que
el modelo desprecia. Hagedorn y Brown corrigen justamente eso: el gas resbala
por el líquido, el líquido se acumula en la cañería y la columna pesa más de lo
que diría una mezcla sin resbalamiento. Ese líquido acumulado es el **hold-up**
``H_L``, y el método lo obtiene de tres láminas empíricas.

Se implementa el **Hagedorn y Brown modificado**, tal como lo presentan Brown y
Beggs (1977), Vol. 1, §2.3332, y Beggs (2003), págs. 84-87 y Apéndice A:

    1. Números adimensionales de Duns y Ros: N_LV, N_GV, N_D y N_L.
    2. CN_L  de la lámina (a)  con N_L.
    3. H_L/ψ de la lámina (b)  con X_H = (N_LV/N_GV^0,575)·(p/p_a)^0,10·CN_L/N_D.
    4. ψ     de la lámina (c)  con X_ψ = N_GV·N_L^0,380 / N_D^2,14.
    5. H_L = ψ·(H_L/ψ).
    6. Las dos modificaciones (Brown Vol. 1, pág. 114):
       a. H_L ≥ λ_L — el hold-up nunca puede ser menor que el sin resbalamiento.
       b. Si el flujo es burbuja (criterio de Orkiszewski), se usa Griffith.
    7. Gradiente = elevación con densidad CON resbalamiento + fricción con el
       factor de Moody (Jain) sobre el Reynolds bifásico de Hagedorn y Brown.

Fórmulas principales (unidades de campo, Beggs 2003, Apéndice A)
----------------------------------------------------------------
    N_LV = 1,938·v_sL·(ρ_L/σ)^0,25          N_GV = 1,938·v_sg·(ρ_L/σ)^0,25
    N_D  = 120,872·d·(ρ_L/σ)^0,5            N_L  = 0,15726·μ_L·(1/(ρ_L·σ³))^0,25

    ρ_s  = ρ_L·H_L + ρ_g·(1 − H_L)          ρ_n = ρ_L·λ_L + ρ_g·(1 − λ_L)
    μ_s  = μ_L^H_L · μ_g^(1−H_L)            N_Re = 1488·ρ_n·v_m·d / μ_s

    dP/dz = ρ_s/144 + f·ρ_n²·v_m² / (2·g_c·d·ρ_s) / 144        [psi/ft]

Se desprecia el término de aceleración, como en el Ejemplo A-1 de Beggs. Brown
(Vol. 1, pág. 117) muestra que sólo pesa con GOR por encima de 3000 scf/bbl y
tubing chico.

Contenido
---------
1. Láminas digitalizadas ............... leer_cnl(), leer_hl_psi(), leer_psi()
2. Propiedades que pide el método ...... tension_superficial_*(), viscosidad_gas_lee()
3. Factor de fricción .................. factor_friccion_moody()
4. Flujo burbuja (Griffith) ............ limite_burbuja(), _griffith()
5. Gradiente de Hagedorn y Brown ....... gradiente_hagedorn_brown()

Nomenclatura
------------
    v_sL, v_sg  velocidades superficiales de líquido y gas       [ft/s]
    v_m         velocidad de la mezcla = v_sL + v_sg              [ft/s]
    λ_L         fracción de líquido sin resbalamiento = v_sL/v_m  [-]
    ρ_L, ρ_g    densidades del líquido y del gas                  [lb/ft³]
    μ_L, μ_g    viscosidades del líquido y del gas                [cp]
    σ           tensión superficial gas-líquido                   [dyn/cm]
    d           diámetro interno de la cañería                    [ft]
    p, p_a      presión del punto y presión base (14,7)           [psia]
    H_L         hold-up de líquido                                [-]
    ψ           factor de corrección secundario                   [-]
    f           factor de fricción de Moody (Darcy)               [-]
    ε           rugosidad absoluta de la cañería                  [ft]
    g_c         32,174 lbm·ft/(lbf·s²)

Referencias
-----------
Hagedorn, A.R. y Brown, K.E. (1965). «Experimental Study of Pressure Gradients
    Occurring During Continuous Two-Phase Flow in Small-Diameter Vertical
    Conduits». JPT 17(4), 475-484.
Brown, K.E. y Beggs, H.D. (1977). «The Technology of Artificial Lift Methods»,
    Vol. 1: §2.2552 (ecs. 2.294-2.296, pág. 96), §2.3332 (págs. 113-117,
    Figs. 2.34, 2.56 y 2.57) y §2.3334 (Griffith en el método de Orkiszewski,
    ecs. 2.345 y 2.348-2.352, pág. 131).
Beggs, H.D. (2003). «Production Optimization Using Nodal Analysis», 2ª ed.:
    pág. 60 (f laminar), pág. 61 (ec. 3-15 de Jain y ε = 0,0006 ft), págs. 80-81
    (ecs. 3-90 a 3-99: viscosidad del gas y tensión superficial), págs. 84-87
    (Fig. 3-15) y Apéndice A (págs. 191-192, Ejemplo A-1).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------
_GC = 32.174          # lbm·ft/(lbf·s²)
_PSI_CONV = 144.0     # lbf/ft² por psi

#: Presión base de la lámina (b): «p_a = base pressure (14.7 psia)» (Beggs
#: 2003, pág. 192).
P_BASE_PSIA = 14.7

#: Velocidad de resbalamiento de las burbujas de Griffith: «a good approximation
#: of an average v_s is 0.8 ft/sec» (Brown Vol. 1, pág. 131).
GRIFFITH_VS_FT_S = 0.8

#: Piso del límite burbuja-tapón de Orkiszewski, ec. 2.345 (Brown Vol. 1,
#: pág. 131): «with the limit (L)_B ≥ 0.13».
LB_MINIMO = 0.13

#: Rugosidad absoluta: «a value of ε = 0.0006 ft is recommended for tubing and
#: line pipe that has been in service for some time» (Beggs 2003, pág. 61). Es
#: el mismo valor con que Beggs resuelve el Ejemplo A-1 (ε/d = 0,0072/2,992).
RUGOSIDAD_FT = 0.0006

#: Reynolds de transición laminar-turbulento: «can be assumed to occur at a
#: Reynolds number of 2100 for flow in a circular pipe» (Beggs 2003, pág. 60).
RE_LAMINAR = 2100.0

# ===========================================================================
# 1. LÁMINAS DIGITALIZADAS
# ===========================================================================

_CHARTS_PATH = Path(__file__).parent.parent / "catalogs" / "hagedorn_brown_charts.json"
_CHARTS: dict | None = None


def _charts() -> dict:
    """Carga una sola vez las tres láminas (``catalogs/hagedorn_brown_charts.json``)."""
    global _CHARTS
    if _CHARTS is None:
        _CHARTS = json.loads(_CHARTS_PATH.read_text(encoding="utf-8"))
    return _CHARTS


def _interpolar(puntos: list, x: float, logx: bool, logy: bool) -> tuple[float, bool]:
    """Interpola una curva leída. Fuera del rango impreso devuelve el extremo.

    Returns:
        ``(valor, fuera_de_rango)``. No se extrapola: el libro no dibuja la
        curva más allá, y prolongarla sería inventarla.
    """
    xs = [p[0] for p in puntos]
    if x <= xs[0]:
        return puntos[0][1], x < xs[0]
    if x >= xs[-1]:
        return puntos[-1][1], x > xs[-1]
    fx = math.log10 if logx else (lambda v: v)
    for (x1, y1), (x2, y2) in zip(puntos, puntos[1:]):
        if x1 <= x <= x2:
            t = (fx(x) - fx(x1)) / (fx(x2) - fx(x1)) if x2 != x1 else 0.0
            if logy:
                return 10 ** (math.log10(y1) + t * (math.log10(y2) - math.log10(y1))), False
            return y1 + t * (y2 - y1), False
    raise AssertionError("inalcanzable")


def leer_cnl(n_l: float) -> tuple[float, bool]:
    """Coeficiente del número de viscosidad CN_L — lámina (a).

    Beggs (2003), Fig. 3-15(a), pág. 85 (= Brown Vol. 1, Fig. 2.56). Ejes
    log-log: se interpola en log-log.

    Returns:
        ``(CN_L, fuera_de_rango)``.
    """
    return _interpolar(_charts()["cnl"]["puntos"], n_l, logx=True, logy=True)


def leer_hl_psi(x_h: float) -> tuple[float, bool]:
    """Factor de hold-up H_L/ψ — lámina (b).

    Beggs (2003), Fig. 3-15(b), pág. 85 (= Brown Vol. 1, Fig. 2.34). Abscisa
    logarítmica, ordenada lineal.

    Returns:
        ``(H_L/ψ, fuera_de_rango)``.
    """
    return _interpolar(_charts()["hl_psi"]["puntos"], x_h, logx=True, logy=False)


def leer_psi(x_psi: float) -> tuple[float, bool]:
    """Factor de corrección secundario ψ — lámina (c).

    Beggs (2003), Fig. 3-15(c), pág. 85 (= Brown Vol. 1, Fig. 2.57). Ejes
    lineales. Por debajo del arranque de la curva ψ = 1,0, que es lo que la
    lámina dibuja y lo que Brown (pág. 114) dice que ocurre en la mayoría de
    los casos: eso NO cuenta como fuera de rango.

    Returns:
        ``(ψ, fuera_de_rango)``.
    """
    puntos = _charts()["psi"]["puntos"]
    if x_psi <= puntos[0][0]:
        return 1.0, False
    return _interpolar(puntos, x_psi, logx=False, logy=False)


# ===========================================================================
# 2. PROPIEDADES QUE PIDE EL MÉTODO
# ===========================================================================

def tension_superficial_petroleo(api: float, t_f: float, p_psia: float) -> float:
    """Tensión superficial gas-petróleo [dyn/cm] — Beggs (2003), ecs. 3-92 a 3-96.

    Ajuste de las láminas de Baker y Swerdloff para crudo muerto a 68 y 100 °F,
    interpolado linealmente en temperatura y corregido por el gas que entra en
    solución con la presión::

        σ_68  = 39 − 0,2571·API                         (3-92)
        σ_100 = 37,5 − 0,2571·API                       (3-93)
        σ_T   = 68 − (T − 68)·(σ_68 − σ_100)/32          (3-94)
        C     = 1,0 − 0,024·p^0,45                      (3-95)
        σ_o   = C·σ_T                                   (3-96)

    Por encima de 100 °F se usa el valor de 100 °F y por debajo de 68 °F el de
    68 °F (Beggs, pág. 81). La ec. 3-95 se anula a 3977 psia: ahí Beggs manda
    usar 1 dyn/cm como valor límite.

    Errata del impreso: la ec. 3-94 dice «σ_T = 68 − …», pero tiene que ser
    σ_68: con 68 como número la interpolación devuelve 68 dyn/cm a 68 °F en vez
    de σ_68. Se implementa σ_68, que es lo que la ecuación pretende (interpolar
    entre los dos valores de las ecs. 3-92 y 3-93).

    Args:
        api: Gravedad del petróleo [°API].
        t_f: Temperatura [°F].
        p_psia: Presión [psia].
    """
    s68 = 39.0 - 0.2571 * api
    s100 = 37.5 - 0.2571 * api
    if t_f <= 68.0:
        s_t = s68
    elif t_f >= 100.0:
        s_t = s100
    else:
        s_t = s68 - (t_f - 68.0) * (s68 - s100) / 32.0
    c = 1.0 - 0.024 * max(p_psia, 0.0) ** 0.45
    return max(c * s_t, 1.0)


def tension_superficial_agua(t_f: float, p_psia: float) -> float:
    """Tensión superficial gas-agua [dyn/cm] — Beggs (2003), ecs. 3-97 a 3-99.

    ::

        σ_w(74)  = 75 − 1,108·p^0,349                   (3-97)
        σ_w(280) = 53 − 0,1048·p^0,637                  (3-98)
        σ_w(T)   = σ_w(74) − (T − 74)·(σ_w(74) − σ_w(280))/206   (3-99)

    Con las mismas limitaciones de temperatura que el caso del petróleo: fuera
    de 74-280 °F se toma el extremo. Se acota a 1 dyn/cm por la misma razón.
    """
    s74 = 75.0 - 1.108 * max(p_psia, 0.0) ** 0.349
    s280 = 53.0 - 0.1048 * max(p_psia, 0.0) ** 0.637
    if t_f <= 74.0:
        s = s74
    elif t_f >= 280.0:
        s = s280
    else:
        s = s74 - (t_f - 74.0) * (s74 - s280) / 206.0
    return max(s, 1.0)


def viscosidad_gas_lee(gas_sg: float, t_f: float, p_psia: float, z: float) -> float:
    """Viscosidad del gas [cp] — Lee et al., en Beggs (2003), ecs. 3-90 y 3-91.

    ::

        μ_g = A·10⁻⁴·exp(B·ρ_g^C)                       (3-90)
        A   = (9,4 + 0,02·M)·T^1,5 / (209 + 19·M + T)
        B   = 3,5 + 0,01·M + 986/T
        C   = 2,4 − 0,2·B
        ρ_g = 0,0433·γ_g·p / (z·T)        [g/cm³]      (3-91)

    con T en °R y M = 28,97·γ_g, el peso molecular del gas (la gravedad del gas
    es, por definición, su peso molecular sobre el del aire).

    En Hagedorn y Brown sólo entra en el Reynolds bifásico, elevada a
    (1 − H_L): su influencia sobre el gradiente es chica.
    """
    t_r = t_f + 460.0
    m = 28.97 * gas_sg
    rho = 0.0433 * gas_sg * p_psia / (z * t_r)
    a = (9.4 + 0.02 * m) * t_r ** 1.5 / (209.0 + 19.0 * m + t_r)
    b = 3.5 + 0.01 * m + 986.0 / t_r
    c = 2.4 - 0.2 * b
    return a * 1e-4 * math.exp(b * rho ** c)


# ===========================================================================
# 3. FACTOR DE FRICCIÓN
# ===========================================================================

def factor_friccion_moody(reynolds: float, rug_relativa: float) -> float:
    """Factor de fricción de Moody (Darcy) [-].

    - Laminar (Re < 2100): f = 64/Re (Beggs 2003, pág. 60).
    - Turbulento: ecuación explícita de Jain, Beggs (2003), ec. 3-15, pág. 61::

          1/√f = 1,14 − 2·log₁₀(ε/d + 21,25/Re^0,9)

      Dentro de ±1 % de Colebrook para 10⁻⁶ < ε/d < 10⁻² y 5×10³ < Re < 10⁸.
      Es la ecuación que el propio Beggs indica para el Ejemplo A-1 («From Fig.
      3-5 or Eq. 3-15»).
    """
    if reynolds <= 0:
        return 0.0
    if reynolds < RE_LAMINAR:
        return 64.0 / reynolds
    return (1.14 - 2.0 * math.log10(rug_relativa + 21.25 / reynolds ** 0.9)) ** -2


# ===========================================================================
# 4. FLUJO BURBUJA — Griffith, con el límite de Orkiszewski
# ===========================================================================

def limite_burbuja(v_m: float, d_ft: float) -> float:
    """Límite burbuja-tapón (L)_B de Orkiszewski, ec. 2.345 (Brown Vol. 1, pág. 131).

    ::

        (L)_B = 1,071 − 0,2218·v_m²/d,    con (L)_B ≥ 0,13

    El flujo es burbuja si q_g/q_t = v_sg/v_m < (L)_B.
    """
    return max(1.071 - 0.2218 * v_m ** 2 / d_ft, LB_MINIMO)


def _griffith(v_sl: float, v_sg: float, rho_l: float, rho_g: float, mu_l: float,
              d_ft: float, eps_ft: float) -> dict:
    """Hold-up y gradiente en flujo burbuja — Griffith (Brown Vol. 1, pág. 131).

    ::

        H_g = ½·[1 + v_m/v_s − √((1 + v_m/v_s)² − 4·v_sg/v_s)]     (2.348)
        ρ   = H_L·ρ_L + H_g·ρ_g                                     (2.349)
        v_L = v_sL / H_L                                            (2.351)
        N_Re = 1488·ρ_L·d·v_L / μ_L                                 (2.352)
        (dP/dz)_f = f·ρ_L·v_L² / (2·g_c·d)                          (2.350)

    con v_s = 0,8 ft/s. En la ec. 2.348 se escribió q_t/(v_s·A_p) = v_m/v_s y
    q_g/(v_s·A_p) = v_sg/v_s, que es lo mismo dividido por el área.
    """
    v_m = v_sl + v_sg
    vs = GRIFFITH_VS_FT_S
    a = 1.0 + v_m / vs
    h_g = 0.5 * (a - math.sqrt(max(a * a - 4.0 * v_sg / vs, 0.0)))
    h_l = 1.0 - h_g
    v_l = v_sl / h_l
    re = 1488.0 * rho_l * d_ft * v_l / mu_l
    f = factor_friccion_moody(re, eps_ft / d_ft)
    rho_s = h_l * rho_l + h_g * rho_g
    return {
        "holdup": h_l, "gas_void": h_g, "rho_s": rho_s, "v_liquido": v_l,
        "reynolds": re, "friction_factor": f,
        "fric_lbft3_ft": f * rho_l * v_l ** 2 / (2.0 * _GC * d_ft),
    }


# ===========================================================================
# 5. GRADIENTE DE HAGEDORN Y BROWN
# ===========================================================================

def gradiente_hagedorn_brown(
    v_sl: float,
    v_sg: float,
    rho_l: float,
    rho_g: float,
    mu_l: float,
    mu_g: float,
    sigma: float,
    d_in: float,
    p_psia: float,
    angle: float = 90.0,
    eps_ft: float = RUGOSIDAD_FT,
) -> dict:
    """Gradiente de presión de Hagedorn y Brown modificado en un punto.

    Recibe las propiedades ya evaluadas a la presión y temperatura del punto,
    así que sirve igual para el camino convencional (PVT de ``pvt.py``) y para
    el método de gas paso a paso (PVT del paso 2a).

    Procedimiento (Beggs 2003, Apéndice A; Brown Vol. 1, §2.3332)
    -------------------------------------------------------------
        1. λ_L, v_m. Si v_sg/v_m < (L)_B el flujo es burbuja: Griffith.
        2. N_LV, N_GV, N_D, N_L.
        3. CN_L de la lámina (a).
        4. X_H y H_L/ψ de la lámina (b).
        5. X_ψ y ψ de la lámina (c).
        6. H_L = ψ·(H_L/ψ), con H_L ≥ λ_L y H_L ≤ 1.
        7. ρ_s, ρ_n, μ_s y N_Re; f de Moody (Jain).
        8. dP/dz = ρ_s·sen θ/144 + f·ρ_n²·v_m²/(2·g_c·d·ρ_s)/144.

    Args:
        v_sl: Velocidad superficial del líquido [ft/s].
        v_sg: Velocidad superficial del gas [ft/s].
        rho_l: Densidad del líquido [lb/ft³].
        rho_g: Densidad del gas [lb/ft³].
        mu_l: Viscosidad del líquido [cp].
        mu_g: Viscosidad del gas [cp].
        sigma: Tensión superficial gas-líquido [dyn/cm].
        d_in: Diámetro interno [in].
        p_psia: Presión del punto [psia]. Entra en X_H.
        angle: Inclinación respecto de la horizontal [°]. 90 = vertical. Las
            láminas se levantaron en pozo vertical; el ángulo sólo afecta el
            término de elevación.
        eps_ft: Rugosidad absoluta [ft].

    Returns:
        dict con ``gravity``, ``friction`` y ``total`` [psi/ft] y todos los
        intermedios (``n_lv``, ``n_gv``, ``n_d``, ``n_l``, ``cnl``, ``x_h``,
        ``hl_psi``, ``x_psi``, ``psi``, ``holdup``, ``holdup_noslip``,
        ``regimen``, ``reynolds``, ``friction_factor``, ``rho_s``, ``rho_n``,
        ``mu_s``…) para que la traza los publique sin recalcular.
        ``fuera_de_lamina`` lista las láminas leídas fuera de su rango impreso.

    Raises:
        ValueError: Si el diámetro, la densidad del líquido o la tensión
            superficial no son físicos.
    """
    if d_in <= 0 or rho_l <= 0 or sigma <= 0 or mu_l <= 0:
        raise ValueError(
            f"Hagedorn-Brown necesita d, ρ_L, σ y μ_L positivos "
            f"(d={d_in}, ρ_L={rho_l}, σ={sigma}, μ_L={mu_l})")

    d_ft = d_in / 12.0
    v_sl = max(v_sl, 1e-8)
    v_sg = max(v_sg, 0.0)
    v_m = v_sl + v_sg
    lam = v_sl / v_m
    rho_n = rho_l * lam + rho_g * (1.0 - lam)
    sin_t = math.sin(math.radians(angle))
    lb = limite_burbuja(v_m, d_ft)

    base = {
        "v_sl": v_sl, "v_sg": v_sg, "v_m": v_m, "holdup_noslip": lam,
        "rho_l": rho_l, "rho_g": rho_g, "rho_n": rho_n, "mu_l": mu_l, "mu_g": mu_g,
        "sigma": sigma, "d_ft": d_ft, "p_psia": p_psia, "lb": lb,
        "eps_relativa": eps_ft / d_ft,
    }

    # --- Modificación (b): flujo burbuja -> Griffith ------------------------
    if v_sg / v_m < lb:
        g = _griffith(v_sl, v_sg, rho_l, rho_g, mu_l, d_ft, eps_ft)
        grav = g["rho_s"] * sin_t / _PSI_CONV
        fric = g["fric_lbft3_ft"] / _PSI_CONV
        return {
            **base, "regimen": "burbuja", "holdup": g["holdup"],
            "rho_s": g["rho_s"], "v_liquido": g["v_liquido"],
            "reynolds": g["reynolds"], "friction_factor": g["friction_factor"],
            "gravity": grav, "friction": fric, "total": grav + fric,
            "fuera_de_lamina": [],
        }

    # --- Números adimensionales (Beggs 2003, Apéndice A, unidades de campo) -
    r = rho_l / sigma
    n_lv = 1.938 * v_sl * r ** 0.25
    n_gv = 1.938 * v_sg * r ** 0.25
    n_d = 120.872 * d_ft * r ** 0.5
    n_l = 0.15726 * mu_l * (1.0 / (rho_l * sigma ** 3)) ** 0.25

    fuera: list[str] = []
    cnl, f_a = leer_cnl(n_l)
    x_h = n_lv * (p_psia / P_BASE_PSIA) ** 0.1 * cnl / (n_gv ** 0.575 * n_d)
    hl_psi, f_b = leer_hl_psi(x_h)
    x_psi = n_gv * n_l ** 0.380 / n_d ** 2.14
    psi, f_c = leer_psi(x_psi)
    if f_a:
        fuera.append(f"CN_L (N_L = {n_l:.4g})")
    if f_b:
        fuera.append(f"H_L/ψ (X_H = {x_h:.3g})")
    if f_c:
        fuera.append(f"ψ (X_ψ = {x_psi:.3g})")

    hl_lamina = psi * hl_psi
    # --- Modificación (a): H_L ≥ λ_L ----------------------------------------
    holdup = min(max(hl_lamina, lam), 1.0)

    rho_s = rho_l * holdup + rho_g * (1.0 - holdup)
    mu_s = mu_l ** holdup * max(mu_g, 1e-6) ** (1.0 - holdup)
    re = 1488.0 * rho_n * v_m * d_ft / mu_s
    f = factor_friccion_moody(re, eps_ft / d_ft)

    grav = rho_s * sin_t / _PSI_CONV
    fric = f * rho_n ** 2 * v_m ** 2 / (2.0 * _GC * d_ft * rho_s) / _PSI_CONV
    return {
        **base, "regimen": "hagedorn_brown",
        "n_lv": n_lv, "n_gv": n_gv, "n_d": n_d, "n_l": n_l,
        "cnl": cnl, "x_h": x_h, "hl_psi": hl_psi, "x_psi": x_psi, "psi": psi,
        "holdup_lamina": hl_lamina, "holdup": holdup,
        "holdup_acotado": hl_lamina < lam,
        "rho_s": rho_s, "mu_s": mu_s, "reynolds": re, "friction_factor": f,
        "gravity": grav, "friction": fric, "total": grav + fric,
        "fuera_de_lamina": fuera,
    }
