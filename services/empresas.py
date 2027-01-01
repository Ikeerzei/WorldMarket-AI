"""Las empresas que sigue el bot y cómo las identifica cada fuente."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Empresa:
    nombre: str
    simbolo: str  # En EODHD, seguido de «.US».
    cik: int  # Identificador en la SEC.
    posiciones: tuple  # En iShares: ticker y comienzo del nombre de cada clase de acciones.
    con_inversiones: bool = True  # Si detalla a la SEC sus inversiones a corto plazo, además del efectivo.
    deuda_a_largo: str = "LongTermDebtNoncurrent"  # Cómo declara a la SEC la deuda que no vence este año.


EMPRESAS = (
    Empresa("Nvidia", "NVDA", 1045810, (("NVDA", "NVIDIA"),)),
    Empresa("Apple", "AAPL", 320193, (("AAPL", "APPLE"),)),
    Empresa("Microsoft", "MSFT", 789019, (("MSFT", "MICROSOFT"),)),
    Empresa("Amazon", "AMZN", 1018724, (("AMZN", "AMAZON"),)),
    # Las dos clases de Alphabet se mueven a la par: pesan juntas y se miran los precios de la A.
    Empresa("Alphabet", "GOOGL", 1652044, (("GOOGL", "ALPHABET"), ("GOOG", "ALPHABET"))),
    Empresa("Broadcom", "AVGO", 1730168, (("AVGO", "BROADCOM"),), con_inversiones=False),
    Empresa("Meta", "META", 1326801, (("META", "META PLATFORMS"),)),
    Empresa("Tesla", "TSLA", 1318605, (("TSLA", "TESLA"),), deuda_a_largo="LongTermDebt"),
    Empresa("Berkshire Hathaway", "BRK-B", 1067983, (("BRK B", "BERKSHIRE HATHAWAY"),)),
    Empresa("JPMorgan Chase", "JPM", 19617, (("JPM", "JPMORGAN CHASE"),)),
    Empresa("Visa", "V", 1403161, (("V", "VISA"),), con_inversiones=False),
)
