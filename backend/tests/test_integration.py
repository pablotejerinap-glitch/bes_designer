"""Validación de punta a punta contra ejemplos impresos.

Los valores del libro van escritos en el propio test: no dependen de ningún
archivo de datos, que es lo que hace que la validación no se pueda romper en
silencio editando un JSON.
"""
from __future__ import annotations

import warnings

import pytest

from tests.brown_pumps import catalogo_con_bombas_del_libro


class TestExample3BBrown:
    """Brown Vol. 2b, §4.53104, Ejemplo #3B, caso 1.

    500 STB/d de petróleo (sin agua) con 500 scf/bbl, 35 °API, γg 0,65, tubing
    2⅜" (ID 1,995 in), 7000 ft, Pwh 200 psi, 120/160 °F, todo el gas a la
    bomba, D-40. El libro recorre el tubing **con Hagedorn y Brown** y lee
    **1300 psi** de presión de descarga; de ahí 209 etapas y 27 hp.

    Con Poettmann y Carpenter —el default del proyecto— el recorrido completo
    da 1558 psi (+19,8 %). Con Hagedorn y Brown, 1429 psi (+9,9 %). El residuo
    no es de la mecánica de H&B: por encima de ~700 psia el hold-up de la lámina
    queda por debajo de λ_L y manda la cota H_L ≥ λ_L, así que el gradiente lo
    fija la densidad sin resbalamiento, es decir el PVT de Standing. El libro
    lee la presión de curvas de gradiente levantadas con su propio PVT.
    """

    P_DESCARGA_LIBRO = 1300.0
    ETAPAS_LIBRO = 209
    HP_LIBRO = 27.0

    @pytest.fixture(scope="class")
    def corridas(self):
        from bes.core.gas_handling import complete_gas_design
        from bes.core.models import (
            DriveMechanism, Fluid, IPRMethod, Reservoir, WellGeometry,
        )
        f = Fluid(oil_api=35, water_cut=0.0, gor=500, gas_sg=0.65, water_sg=1.07,
                  oil_viscosity_dead=None, viscosity_temp_ref=None,
                  bubble_point_pressure=2000, h2s_content=0, co2_content=0,
                  sand_production=False)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            r = Reservoir(static_pressure=1000, bubble_point=2000, test_pwf=500,
                          test_rate=500, ipr_method=IPRMethod.VOGEL, reservoir_temp=160,
                          drive_mechanism=DriveMechanism.SOLUTION_GAS)
        w = WellGeometry(total_depth=7000, casing_od=5.5, casing_weight=17,
                         casing_id=4.892, tubing_od=2.375, tubing_id=1.995,
                         perforations_top=6950, perforations_bottom=7000,
                         deviation_max=0, wellhead_temp=120)
        cm = catalogo_con_bombas_del_libro()
        return {
            m: complete_gas_design(r, f, w, 7000.0, 500.0, cm, wellhead_pressure=200.0,
                                   fixed_pump_model="D-40", pressure_loss_method=m)
            for m in ("poettmann_carpenter", "hagedorn_brown")
        }

    def test_hagedorn_brown_se_acerca_a_los_1300_psi_impresos(self, corridas):
        p_hb = corridas["hagedorn_brown"]["p_discharge"]
        p_pc = corridas["poettmann_carpenter"]["p_discharge"]
        err_hb = abs(p_hb - self.P_DESCARGA_LIBRO) / self.P_DESCARGA_LIBRO
        err_pc = abs(p_pc - self.P_DESCARGA_LIBRO) / self.P_DESCARGA_LIBRO
        assert err_hb < err_pc
        assert p_hb == pytest.approx(1429.1, abs=1.0)      # +9,9 % sobre el impreso
        assert err_hb < 0.11

    def test_el_default_sigue_siendo_poettmann_carpenter(self, corridas):
        assert corridas["poettmann_carpenter"]["p_discharge"] == pytest.approx(1557.6, abs=1.0)

    def test_etapas_y_potencia_con_hagedorn_brown(self, corridas):
        inc = corridas["hagedorn_brown"]["increment_design"]
        assert inc["total_stages"] == pytest.approx(self.ETAPAS_LIBRO, rel=0.08)   # 223
        assert inc["total_hp"] == pytest.approx(self.HP_LIBRO, rel=0.08)           # 28,95
