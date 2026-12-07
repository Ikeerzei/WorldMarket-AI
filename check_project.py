
from pathlib import Path
from datetime import date, timedelta
from tempfile import TemporaryDirectory
from unittest.mock import patch


RUTA = Path(__file__).resolve().parent


# COMPROBAR SINTAXIS

def comprobar_sintaxis():

    archivos = list(RUTA.glob("*.py"))

    for carpeta in [
        "ai",
        "analysis",
        "database",
        "services",
        "ui"
    ]:

        archivos.extend(
            (RUTA / carpeta).rglob("*.py")
        )

    for archivo in archivos:

        compile(
            archivo.read_text(encoding="utf-8-sig"),
            str(archivo),
            "exec"
        )

        print(f"[OK] {archivo.relative_to(RUTA)}")

    print(f"\nArchivos comprobados: {len(archivos)}")


# COMPROBAR IMPORTACIONES

def comprobar_importaciones():

    import main

    from services.report_service import generar_informe
    from database.daily_radar import obtener_radar_diario
    from ui.report_embed import crear_embed
    from ui.radar_embed import crear_radar_embed

    assert main.bot.get_command("act") is not None
    assert main.bot.get_command("intact") is not None

    print("[OK] Importaciones y comandos de Discord")


# COMPROBAR CÁLCULOS FINANCIEROS

def comprobar_calculos():

    from analysis.trends import calcular_variacion
    from analysis.company_analysis import (
        calcular_rendimiento_eur
    )

    variacion = calcular_variacion(100, 110)

    assert abs(variacion - 10) < 0.0001

    rendimiento = calcular_rendimiento_eur({
        "precio_anterior": 100,
        "precio_actual": 110,
        "eur_por_divisa_anterior": 0.90,
        "eur_por_divisa_actual": 0.90
    })

    assert abs(rendimiento - 10) < 0.0001

    print("[OK] Calculos financieros")


# COMPROBAR MODELO ESTADÍSTICO

def comprobar_predicciones():

    from analysis.predictions import generar_estadisticas
    from analysis.backtesting import ejecutar_backtest

    # Datos simulados, no cotizaciones reales

    datos = {
        "precios": [
            100 + i
            for i in range(400)
        ],

        "fechas": [
            (
                date(2020, 1, 1)
                + timedelta(days=i)
            ).isoformat()
            for i in range(400)
        ],

        "fuente": "Datos de prueba"
    }

    estadisticas = generar_estadisticas(datos)
    backtest = ejecutar_backtest(datos)

    assert (
        estadisticas["resultados"]["proxima_sesion"]
        ["historico_general"]["frecuencia_subidas_pct"]
        == 100
    )

    assert (
        backtest["resultados"]["proxima_sesion"]
        ["precision_pct"] == 100
    )

    print("[OK] Modelo estadistico y backtesting")


# COMPROBAR ALMACENAMIENTO DEL RADAR

def comprobar_radar():

    from database import storage

    from database.daily_radar import (
        guardar_radar,
        consultar_radar
    )

    # Utilizar una base de datos temporal

    with TemporaryDirectory() as carpeta:

        ruta = Path(carpeta)

        with patch.object(
            storage, "CARPETA_DATOS", ruta
        ), patch.object(
            storage, "RUTA_DB", ruta / "test.db"
        ):

            fecha = "2026-01-01"

            guardar_radar(
                fecha,
                {"activo": "EMPRESA_A"}
            )

            guardar_radar(
                fecha,
                {"activo": "EMPRESA_B"}
            )

            resultado = consultar_radar(fecha)

            assert resultado["activo"] == "EMPRESA_A"

    print("[OK] Almacenamiento diario de !intact")


# EJECUTAR TODAS LAS COMPROBACIONES

if __name__ == "__main__":

    print("\nWORLDMARKET AI - DIAGNOSTICO\n")

    comprobar_sintaxis()
    comprobar_importaciones()
    comprobar_calculos()
    comprobar_predicciones()
    comprobar_radar()

    print("\nTODAS LAS COMPROBACIONES SUPERADAS")
