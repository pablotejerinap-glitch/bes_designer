"""Hagedorn y Brown modificado (bes.core.hagedorn_brown).

Tres frentes:

1. Las LÁMINAS digitalizadas contra lo impreso: las lecturas que el propio
   Beggs hace en el Ejemplo A-1 y una segunda digitalización, independiente,
   de las mismas curvas en Brown y Beggs (1977) Vol. 1.
2. El EJEMPLO A-1 de Beggs (2003, págs. 191-192) de punta a punta, con cada
   intermedio impreso escrito acá — sin depender de ningún archivo de datos.
3. La INTEGRACIÓN en el motor: el default no se movió, y elegir H&B llega al
   recorrido, al TDH, a la traza y al método de gas paso a paso.
"""
from __future__ import annotations

import pytest

from bes.core import hagedorn_brown as hb


# ===========================================================================
# 1. Láminas contra el impreso
# ===========================================================================

class TestLasLaminasReproducenLoImpreso:
    """Beggs (2003), Ejemplo A-1, pág. 192: las tres lecturas que hace el libro."""

    def test_cnl_del_ejemplo(self):
        # «N_L = 0.0024 ... From Fig. 3-15a, CN_L = 0.002»
        cnl, fuera = hb.leer_cnl(0.0024)
        assert cnl == pytest.approx(0.002, rel=0.05)
        assert not fuera

    def test_hl_psi_del_ejemplo(self):
        # «X_H = 7.53 × 10⁻⁵ ... From Fig. 3-15b, H_L/ψ = 0.29»
        hl_psi, fuera = hb.leer_hl_psi(7.53e-5)
        assert hl_psi == pytest.approx(0.29, abs=0.01)
        assert not fuera

    def test_psi_del_ejemplo(self):
        # «X_ψ = 2.28 × 10⁻³ ... From Fig. 3-15c, ψ = 1.0»
        psi, fuera = hb.leer_psi(2.28e-3)
        assert psi == 1.0
        assert not fuera


class TestLasLaminasCoincidenConBrownVol1:
    """Segunda digitalización, independiente, de las mismas curvas en Brown y
    Beggs (1977) Vol. 1: Fig. 2.56 (CN_L), Fig. 2.34 (H_L/ψ) y Fig. 2.57 (ψ),
    págs. 104 y 114. Es otra impresión, con otro escaneo y otra calibración de
    ejes: si las dos lecturas coinciden, el error de digitalizar queda acotado.
    """

    BROWN_FIG_2_56 = [(0.003, 0.002009), (0.01, 0.002408), (0.03, 0.003252),
                      (0.1, 0.006473), (0.3, 0.01062)]
    BROWN_FIG_2_34 = [(3e-6, 0.0661), (1e-5, 0.1456), (3e-5, 0.2052), (1e-4, 0.328),
                      (3e-4, 0.5267), (1e-3, 0.814), (3e-3, 0.9573), (5e-3, 0.9808)]
    BROWN_FIG_2_57 = [(0.015, 1.029), (0.02, 1.095), (0.025, 1.222), (0.03, 1.399),
                      (0.04, 1.595), (0.05, 1.688), (0.07, 1.781), (0.085, 1.821)]

    @pytest.mark.parametrize("n_l, brown", BROWN_FIG_2_56)
    def test_cnl(self, n_l, brown):
        assert hb.leer_cnl(n_l)[0] == pytest.approx(brown, rel=0.06)

    @pytest.mark.parametrize("x_h, brown", BROWN_FIG_2_34)
    def test_hl_psi(self, x_h, brown):
        assert hb.leer_hl_psi(x_h)[0] == pytest.approx(brown, abs=0.025)

    @pytest.mark.parametrize("x_psi, brown", BROWN_FIG_2_57)
    def test_psi(self, x_psi, brown):
        assert hb.leer_psi(x_psi)[0] == pytest.approx(brown, abs=0.025)


class TestLasLaminasNoSeExtrapolan:
    def test_fuera_de_rango_toma_el_extremo_y_avisa(self):
        bajo, f_bajo = hb.leer_hl_psi(1e-8)
        alto, f_alto = hb.leer_hl_psi(1.0)
        assert f_bajo and f_alto
        pts = hb._charts()["hl_psi"]["puntos"]
        assert bajo == pts[0][1] and alto == pts[-1][1]

    def test_psi_vale_uno_antes_del_arranque_de_la_curva(self):
        assert hb.leer_psi(0.0) == (1.0, False)
        assert hb.leer_psi(0.005) == (1.0, False)

    def test_las_curvas_son_monotonas(self):
        for clave in ("cnl", "hl_psi", "psi"):
            pts = hb._charts()[clave]["puntos"]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            assert xs == sorted(xs), clave
            assert all(b >= a - 1e-9 for a, b in zip(ys, ys[1:])), clave

    def test_el_source_declara_que_es_lectura_pendiente_de_verificar(self):
        src = hb._charts()["_source"]
        assert "LEÍDAS" in src and "PENDIENTE de verificación" in src


# ===========================================================================
# 2. Ejemplo A-1 de Beggs (2003), págs. 191-192
# ===========================================================================

class TestEjemploA1DeBeggs:
    """p̄ = 1500 psia, T = 180 °F, d = 2,992 in, μ_g = 0,012 cp, μ_L = 0,45 cp,
    σ = 25 dyn/cm, v_sg = 30 ft/s, v_sL = 5 ft/s, ε = 0,0006 ft,
    ρ_L = 50 lb/ft³, ρ_g = 8 lb/ft³."""

    @pytest.fixture(scope="class")
    def r(self):
        return hb.gradiente_hagedorn_brown(
            v_sl=5.0, v_sg=30.0, rho_l=50.0, rho_g=8.0, mu_l=0.45, mu_g=0.012,
            sigma=25.0, d_in=2.992, p_psia=1500.0,
        )

    def test_no_es_flujo_burbuja(self, r):
        assert r["regimen"] == "hagedorn_brown"

    def test_numeros_adimensionales(self, r):
        assert r["n_lv"] == pytest.approx(11.52, rel=0.002)
        assert r["n_gv"] == pytest.approx(69.14, rel=0.002)
        # El libro redondea d a 0,249 ft; con 2,992/12 = 0,24933 da 42,62.
        assert r["n_d"] == pytest.approx(42.56, rel=0.003)
        assert r["n_l"] == pytest.approx(0.0024, rel=0.01)

    def test_holdup(self, r):
        assert r["x_h"] == pytest.approx(7.53e-5, rel=0.02)
        assert r["x_psi"] == pytest.approx(2.28e-3, rel=0.01)
        assert r["psi"] == 1.0
        assert r["holdup"] == pytest.approx(0.29, abs=0.005)

    def test_densidad_reynolds_y_friccion(self, r):
        assert r["rho_s"] == pytest.approx(20.18, rel=0.01)
        assert r["mu_s"] == pytest.approx(0.034, rel=0.01)
        assert r["reynolds"] == pytest.approx(5.29e6, rel=0.02)
        # «From Fig. 3-5 or Eq. 3-15, f = 0.025»
        assert r["friction_factor"] == pytest.approx(0.025, abs=0.0005)

    def test_gradiente_impreso(self, r):
        # «dp/dh = 38.72 lb/ft³ = 0.269 psi/ft»
        assert r["total"] == pytest.approx(0.269, rel=0.01)


class TestModificaciones:
    def test_el_holdup_nunca_es_menor_que_el_sin_resbalamiento(self):
        # Mucho líquido, poco gas, cañería ancha: la lámina daría menos que λ_L.
        r = hb.gradiente_hagedorn_brown(
            v_sl=1.6, v_sg=1.8, rho_l=58.5, rho_g=0.44, mu_l=8.5, mu_g=0.011,
            sigma=44.5, d_in=2.441, p_psia=128.4,
        )
        assert r["holdup"] >= r["holdup_noslip"]

    def test_sin_gas_es_una_sola_fase_liquida(self):
        r = hb.gradiente_hagedorn_brown(
            v_sl=2.0, v_sg=0.0, rho_l=60.0, rho_g=1.0, mu_l=1.0, mu_g=0.01,
            sigma=30.0, d_in=2.441, p_psia=1000.0,
        )
        assert r["regimen"] == "burbuja"
        assert r["holdup"] == pytest.approx(1.0)
        assert r["gravity"] == pytest.approx(60.0 / 144.0)

    def test_griffith_en_flujo_burbuja(self):
        # v_sg/v_m = 0,1 < L_B (≈ 1 a esta velocidad baja): Griffith.
        r = hb.gradiente_hagedorn_brown(
            v_sl=0.9, v_sg=0.1, rho_l=55.0, rho_g=3.0, mu_l=2.0, mu_g=0.015,
            sigma=25.0, d_in=2.441, p_psia=1500.0,
        )
        assert r["regimen"] == "burbuja"
        # H_g = ½·[1 + v_m/v_s − √((1 + v_m/v_s)² − 4·v_sg/v_s)], v_s = 0,8
        a = 1.0 + 1.0 / 0.8
        hg = 0.5 * (a - (a * a - 4 * 0.1 / 0.8) ** 0.5)
        assert r["holdup"] == pytest.approx(1.0 - hg)

    def test_limite_burbuja_tiene_piso(self):
        assert hb.limite_burbuja(30.0, 0.2) == hb.LB_MINIMO


class TestPropiedades:
    def test_tension_del_petroleo_a_68_y_100_F(self):
        # Errata del impreso resuelta: a 68 °F vale σ_68·C, no 68·C.
        c = 1.0 - 0.024 * 500.0 ** 0.45
        assert hb.tension_superficial_petroleo(30.0, 68.0, 500.0) == pytest.approx(
            (39.0 - 0.2571 * 30.0) * c)
        assert hb.tension_superficial_petroleo(30.0, 150.0, 500.0) == pytest.approx(
            (37.5 - 0.2571 * 30.0) * c)

    def test_tension_se_acota_a_un_dyn_cm(self):
        assert hb.tension_superficial_petroleo(30.0, 150.0, 5000.0) == 1.0

    def test_friccion_laminar(self):
        assert hb.factor_friccion_moody(1000.0, 0.001) == pytest.approx(0.064)


# ===========================================================================
# 3. Integración en el motor
# ===========================================================================

def _fluido():
    from bes.core.models import Fluid
    return Fluid(oil_api=35, water_cut=0.0, gor=500, gas_sg=0.65, water_sg=1.07,
                 oil_viscosity_dead=None, viscosity_temp_ref=None,
                 bubble_point_pressure=2000, h2s_content=0, co2_content=0,
                 sand_production=False)


class TestElRecorridoAceptaElMetodo:
    def test_el_default_no_cambio(self):
        from bes.core.multiphase import calculate_discharge_pressure as c
        f = _fluido()
        assert c(f, 1.995, 7000, 200, 500, 160, 120) == c(
            f, 1.995, 7000, 200, 500, 160, 120, method=None)

    def test_hagedorn_brown_da_otra_presion(self):
        from bes.core.multiphase import calculate_discharge_pressure as c
        f = _fluido()
        p_pc = c(f, 1.995, 7000, 200, 500, 160, 120)
        p_hb = c(f, 1.995, 7000, 200, 500, 160, 120, method="hagedorn_brown")
        assert p_hb != pytest.approx(p_pc, rel=0.01)


class TestElTdhConHagedornBrown:
    @pytest.fixture(scope="class")
    def tdh(self):
        from bes.core.models import (
            DesignObjectives, DriveMechanism, IPRMethod, Reservoir,
            SurfaceConditions, WellGeometry,
        )
        from bes.core.tdh import calculate_tdh
        r = Reservoir(static_pressure=2045, bubble_point=1883, test_pwf=600, test_rate=800,
                      ipr_method=IPRMethod.VOGEL, reservoir_temp=185,
                      drive_mechanism=DriveMechanism.SOLUTION_GAS)
        from bes.core.models import Fluid
        f = Fluid(oil_api=30, water_cut=0.45, gor=820, gas_sg=0.65, water_sg=1.019,
                  oil_viscosity_dead=None, viscosity_temp_ref=None,
                  bubble_point_pressure=1883, h2s_content=0, co2_content=0,
                  sand_production=False)
        w = WellGeometry(total_depth=7300, casing_od=5.5, casing_weight=17, casing_id=4.892,
                         tubing_od=2.875, tubing_id=2.441, perforations_top=7299,
                         perforations_bottom=7300, deviation_max=0, wellhead_temp=70)
        s = SurfaceConditions(wellhead_pressure_required=100, flowline_length=0,
                              flowline_id=4, flowline_elevation_change=0,
                              separator_pressure=100, power_supply_voltage=4160,
                              frequency=50)
        o = DesignObjectives(target_flow_rate=800, safety_margin_depth=0,
                             allow_gas_venting=False, design_life_years=5, use_vsd=False,
                             max_gip=1.0, pressure_loss_method="hagedorn_brown")
        return calculate_tdh(r, f, w, s, o, pump_depth=7000, pip=572.0)

    def test_usa_hagedorn_brown(self, tdh):
        assert tdh["friction_method"] == "hagedorn_brown"
        assert tdh["tubing_friction_ft"] > 0

    def test_no_avisa_contradiccion_con_la_fisica(self, tdh):
        """La física pide multifásico; H&B lo es. No hay nada que avisar."""
        assert not any("contradice" in a or "correspondería" in a
                       for a in tdh["pressure_loss_warnings"])

    def test_la_traza_publica_la_cadena_de_hagedorn_brown(self, tdh):
        claves = {f["key"] for f in tdh["formulas"]}
        assert "friccion_hb" in claves
        assert {"hb_n_lv", "hb_holdup", "hb_gradiente_total"} <= claves or \
               {"hb_griffith_holdup", "hb_gradiente_total"} <= claves


class TestElMetodoDeGasPasoAPaso:
    def test_paso5_con_hagedorn_brown_publica_el_holdup(self):
        from bes.core.gas_paso_a_paso import paso5_descarga
        res, pasos = paso5_descarga(100.0, 70.0, 180.0, 7000.0, 800.0, 0.45, 122.87, 30.0,
                                    0.65, 1.019, 2.441, metodo="hagedorn_brown")
        nombres = [p.nombre for p in pasos]
        assert res["metodo"] == "hagedorn_brown"
        assert "Hold-up de líquido" in nombres
        assert any(n.startswith("Factor de hold-up (lámina b)") for n in nombres)

    def test_rechaza_las_monofasicas(self):
        from bes.core.gas_paso_a_paso import calcular
        with pytest.raises(ValueError, match="multifásica"):
            calcular(2045, 1883, 600, 800, 800, 30, 0.45, 820, 0.65, 1.019, 70, 185, 7300,
                     7000, metodo_perdida="hazen_williams")

    def test_automatico_es_poettmann_carpenter(self):
        from bes.core.gas_paso_a_paso import calcular
        res, bloques = calcular(2045, 1883, 600, 800, 800, 30, 0.45, 820, 0.65, 1.019, 70, 185,
                                7300, 7000, p_boca=100.0, d_tubing_in=2.441)
        assert res["descarga"]["metodo"] == "poettmann_carpenter"


class TestLaApiAceptaLosCuatroMetodos:
    @pytest.mark.parametrize("metodo", ["poettmann_carpenter", "hagedorn_brown",
                                        "hazen_williams", "darcy_weisbach", None])
    def test_objetivos(self, metodo):
        from bes.api.schemas.inputs import ObjectivesSchema as ObjectivesInput
        o = ObjectivesInput(target_flow_rate=800, safety_margin_depth=0,
                            allow_gas_venting=False, design_life_years=5, use_vsd=False,
                            pressure_loss_method=metodo)
        assert o.pressure_loss_method == metodo
