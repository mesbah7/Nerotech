from datetime import date
from decimal import Decimal
from urllib.parse import urlencode

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.shortcuts import redirect, render

from .forms import TreasuryForm
from .ledger import entry_ledger
from .models import TreasuryEntry
from .permissions import perm_required

ZERO = Decimal("0")


def _sums(qs):
    agg = qs.aggregate(d=Sum("amount", filter=Q(kind="deposit")), w=Sum("amount", filter=Q(kind="withdraw")))
    return agg["d"] or ZERO, agg["w"] or ZERO


def treasury_balance():
    deposits, withdrawals = _sums(TreasuryEntry.objects.all())
    return deposits - withdrawals


def _date(value):
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


@perm_required("treasury_view")
def treasury(request):
    form = TreasuryForm()
    if request.method == "POST":
        if request.POST.get("action") == "delete":
            if not request.user.has_perm("core.treasury_delete"):
                return render(request, "403.html", status=403)
            eid = request.POST.get("id", "")
            if eid.isdigit():  # automatic entries (with a ref) are never deleted here
                TreasuryEntry.objects.filter(pk=int(eid), ref="").delete()
                messages.success(request, "تم حذف الحركة.")
            return redirect("treasury")
        if not request.user.has_perm("core.treasury_add"):
            return render(request, "403.html", status=403)
        form = TreasuryForm(request.POST)
        if form.is_valid():
            entry = form.save(commit=False)
            entry.user = request.user
            party = form.cleaned_data.get("party")
            if party:  # "s:3" = supplier 3, "c:5" = customer 5
                kind, pid = party.split(":")
                if kind == "s":
                    entry.supplier_id = int(pid)
                else:
                    entry.customer_id = int(pid)
                entry.category = "sale" if entry.kind == "deposit" else "purchase"
            entry.save()
            messages.success(request, "تم تسجيل الحركة.")
            return redirect("treasury")

    qs = TreasuryEntry.objects.select_related("user", "supplier", "customer").order_by("-created_at", "-id")
    d_from, d_to = request.GET.get("from", ""), request.GET.get("to", "")
    kind = request.GET.get("kind", "")
    if _date(d_from):
        qs = qs.filter(created_at__date__gte=_date(d_from))
    if _date(d_to):
        qs = qs.filter(created_at__date__lte=_date(d_to))
    if kind in ("deposit", "withdraw"):
        qs = qs.filter(kind=kind)
    deposits, withdrawals = _sums(qs)

    running, after = ZERO, {}  # balance after each entry, over all entries
    for eid, k, amt in TreasuryEntry.objects.order_by("created_at", "id").values_list("id", "kind", "amount"):
        running += amt if k == "deposit" else -amt
        after[eid] = running
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    ledger = entry_ledger(page.object_list)
    for e in page:
        e.balance = after.get(e.pk)
        e.before, e.after = ledger.get(e.pk, (None, None))
        e.party_name = e.supplier or e.customer

    return render(request, "treasury.html", {
        "form": form, "page": page, "balance": running, "deposits": deposits, "withdrawals": withdrawals,
        "d_from": d_from, "d_to": d_to, "kind": kind,
        "qstr": urlencode({k: v for k, v in request.GET.items() if k != "page"}),
    })
