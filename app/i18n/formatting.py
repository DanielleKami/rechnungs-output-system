"""Zahlen, Geld, Datum und Laender so schreiben, wie man es in der jeweiligen Sprache erwartet.

    Deutsch:     1.142,40 €     09.12.2026
    Englisch:    €1,142.40      9 Dec 2026
    Franzoesisch: 1 142,40 €    9 déc. 2026

Die Bibliothek Babel kennt diese Regeln fuer fast alle Sprachen der Welt.
"""
from datetime import date
from decimal import Decimal

from babel import Locale
from babel.dates import format_date
from babel.numbers import format_currency, format_decimal

LOCALES = {"de": "de_DE", "en": "en_GB", "fr": "fr_FR"}


def _pdf_safe(text: str) -> str:
    # Franzoesisch nutzt ein sehr schmales Leerzeichen (U+202F) als Tausendertrenner.
    # Die Standardschrift im PDF kennt dieses Zeichen nicht -> normales geschuetztes Leerzeichen.
    return text.replace(" ", " ")


class Formatter:
    def __init__(self, lang: str, currency: str = "EUR"):
        self.locale = LOCALES.get(lang, "de_DE")
        self.currency = currency

    def money(self, value: Decimal) -> str:
        return _pdf_safe(format_currency(value, self.currency, locale=self.locale))

    def date(self, value: date | None) -> str:
        return format_date(value, format="medium", locale=self.locale) if value else ""

    def number(self, value: Decimal) -> str:
        """Menge ohne unnoetige Nullen: 8.000 -> 8, 2.500 -> 2,5"""
        return _pdf_safe(format_decimal(value, format="#,##0.###", locale=self.locale))

    def percent(self, value: Decimal) -> str:
        return f"{format_decimal(value, format='0.##', locale=self.locale)} %"

    def country(self, code: str) -> str:
        """Laendername in der Rechnungssprache: GB -> 'Vereinigtes Königreich' / 'United Kingdom'."""
        return Locale.parse(self.locale).territories.get(code.upper(), code)
