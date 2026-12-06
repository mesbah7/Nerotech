"""Running balances of suppliers (what we owe them) and customers (what they owe us)."""
from collections import defaultdict
from decimal import Decimal

from django.db.models import Sum

from .models import PurchaseInvoice, SaleInvoice, TreasuryEntry

ZERO = Decimal("0")
_SETUP = {"supplier": (PurchaseInvoice, "supplier"), "customer": (SaleInvoice, "customer")}


def _signed(total, is_return):
    return -total if is_return else total


def _delta(party_type, entry_kind, amount):
    """Effect of one treasury entry on the party's balance."""
    if party_type == "supplier":      # paying a supplier lowers what we owe
        return -amount if entry_kind == "withdraw" else amount
    return -amount if entry_kind == "deposit" else amount  # receiving from a customer lowers what he owes


def describe(party_type, balance):
    if balance == 0:
        return "مسدد"
    amount = f"{abs(balance):.2f}"
    if party_type == "supplier":
        return f"علينا {amount}" if balance > 0 else f"لينا {amount}"
    return f"عليه {amount}" if balance > 0 else f"له {amount}"


def _invoice_totals(model, fk):
    """{party id: sum of invoice totals} with returns counted as negative."""
    out = defaultdict(lambda: ZERO)
    for row in model.objects.filter(**{f"{fk}__isnull": False}).values(fk, "is_return").annotate(t=Sum("total")):
        out[row[fk]] += _signed(row["t"], row["is_return"])
    return out


def balances(party_type):
    """{party id: current balance}"""
    model, fk = _SETUP[party_type]
    out = defaultdict(lambda: ZERO, _invoice_totals(model, fk))
    if party_type == "supplier":  # goods we sold to the supplier offset what we owe him
        for pid, total in _invoice_totals(SaleInvoice, "supplier").items():
            out[pid] -= total
    for row in (TreasuryEntry.objects.filter(**{f"{fk}__isnull": False})
                .values(fk, "kind").annotate(a=Sum("amount"))):
        out[row[fk]] += _delta(party_type, row["kind"], row["a"])
    return dict(out)


def entry_ledger(entries):
    """{entry id: (balance text before, balance text after)} for entries linked to a party."""
    wanted = defaultdict(set)
    for e in entries:
        if e.supplier_id:
            wanted[("supplier", e.supplier_id)].add(e.pk)
        elif e.customer_id:
            wanted[("customer", e.customer_id)].add(e.pk)
    result = {}
    for (ptype, pid), ids in wanted.items():
        model, fk = _SETUP[ptype]
        events = [(at, 0, i, _signed(total, ret), None) for i, total, at, ret in
                  model.objects.filter(**{fk: pid}).values_list("id", "total", "created_at", "is_return")]
        if ptype == "supplier":
            events += [(at, 0, i, -_signed(total, ret), None) for i, total, at, ret in
                       SaleInvoice.objects.filter(supplier_id=pid).values_list("id", "total", "created_at", "is_return")]
        events += [(at, 1, i, _delta(ptype, kind, amt), i) for i, kind, amt, at in
                   TreasuryEntry.objects.filter(**{fk: pid}).values_list("id", "kind", "amount", "created_at")]
        events.sort(key=lambda ev: (ev[0], ev[1], ev[2]))
        running = ZERO
        for _at, _typ, _id, delta, entry_id in events:
            before, running = running, running + delta
            if entry_id in ids:
                result[entry_id] = (describe(ptype, before), describe(ptype, running))
    return result


def statement(ptype, pid):
    """Chronological events of one party: [(when, order, id, label, delta)]."""
    model, fk = _SETUP[ptype]
    names = ({False: "فاتورة شراء", True: "مردود شراء"} if ptype == "supplier"
             else {False: "فاتورة بيع", True: "مردود بيع"})
    events = [(inv.created_at, 0, inv.pk, f"{names[inv.is_return]} {inv.number}", _signed(inv.total, inv.is_return))
              for inv in model.objects.filter(**{fk: pid})]
    if ptype == "supplier":
        sold = {False: "فاتورة بيع للمورد", True: "مردود بيع من المورد"}
        events += [(inv.created_at, 0, inv.pk, f"{sold[inv.is_return]} {inv.number}", -_signed(inv.total, inv.is_return))
                   for inv in SaleInvoice.objects.filter(supplier_id=pid)]
    for e in TreasuryEntry.objects.filter(**{fk: pid}):
        if ptype == "supplier":
            verb = "دفعة للمورد" if e.kind == "withdraw" else "استلام من المورد"
        else:
            verb = "تحصيل من العميل" if e.kind == "deposit" else "دفع للعميل"
        events.append((e.created_at, 1, e.pk, f"{verb} - {e.note}" if e.note else verb,
                       _delta(ptype, e.kind, e.amount)))
    events.sort(key=lambda ev: (ev[0], ev[1], ev[2]))
    return events
