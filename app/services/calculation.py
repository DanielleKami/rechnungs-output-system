"""Reine Rechenfunktionen fuer Geldbetraege."""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    """Kaufmaennisch auf 2 Stellen runden. Niemals float fuer Geld verwenden!"""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class VatGroup:
    """Eine Zeile der USt-Aufschluesselung, z.B. '19 % auf 960,00 EUR = 182,40 EUR'."""
    rate: Decimal
    net: Decimal
    vat: Decimal


def vat_breakdown(items) -> list[VatGroup]:
    """Netto und Steuer PRO STEUERSATZ (wie § 14 UStG und EN 16931 es verlangen).
    Sortiert vom hoechsten zum niedrigsten Steuersatz."""
    net_by_rate: dict[Decimal, Decimal] = {}
    for item in items:
        net_by_rate[item.vat_rate] = net_by_rate.get(item.vat_rate, Decimal("0")) + item.line_net
    return [
        VatGroup(rate=rate, net=money(net), vat=money(net * rate / 100))
        for rate, net in sorted(net_by_rate.items(), reverse=True)
    ]


def calculate_totals(items) -> tuple[Decimal, Decimal, Decimal]:
    """Netto, USt, Brutto - aufgebaut aus der Aufschluesselung."""
    groups = vat_breakdown(items)
    net = sum((g.net for g in groups), Decimal("0"))
    vat = sum((g.vat for g in groups), Decimal("0"))
    return money(net), money(vat), money(net + vat)
