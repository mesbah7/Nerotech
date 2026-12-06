from datetime import date

from django.db.models import Case, Count, DecimalField, ExpressionWrapper, F, Q, Sum, When
from django.db.models.functions import TruncDate
from django.shortcuts import render
from django.utils import timezone

from .inventory import with_stock
from .ledger import ZERO, describe, statement
from .models import Customer, Item, PurchaseInvoice, SaleInvoice, SaleLine, Supplier
from .permissions import perm_required

MONEY = DecimalField(max_digits=20, decimal_places=5)


def _range(request):
    today = timezone.localdate()

    def parse(value, default):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return default

    return parse(request.GET.get("from", ""), today.replace(day=1)), parse(request.GET.get("to", ""), today)


def _net():
    """Invoice totals with returns counted as negative."""
    return Sum(Case(When(is_return=True, then=-F("total")), default=F("total"), output_field=MONEY))


@perm_required("reports_view")
def hub(request):
    return render(request, "reports.html")


@perm_required("reports_view")
def sales_report(request):
    d_from, d_to = _range(request)
    inv = SaleInvoice.objects.filter(created_at__date__gte=d_from, created_at__date__lte=d_to)
    a = inv.aggregate(sales=Sum("total", filter=Q(is_return=False)), n_sales=Count("id", filter=Q(is_return=False)),
                      returns=Sum("total", filter=Q(is_return=True)), n_returns=Count("id", filter=Q(is_return=True)))
    lines = SaleLine.objects.filter(invoice__created_at__date__gte=d_from, invoice__created_at__date__lte=d_to)
    rev = ExpressionWrapper(F("qty") * F("price"), output_field=MONEY)
    cost = ExpressionWrapper(F("qty") * F("cost_price"), output_field=MONEY)
    sold, back = Q(invoice__is_return=False), Q(invoice__is_return=True)
    la = lines.aggregate(rev_s=Sum(rev, filter=sold), cost_s=Sum(cost, filter=sold),
                         rev_r=Sum(rev, filter=back), cost_r=Sum(cost, filter=back))
    z = lambda v: v or ZERO  # noqa: E731
    profit = (z(la["rev_s"]) - z(la["cost_s"])) - (z(la["rev_r"]) - z(la["cost_r"]))
    days = (inv.annotate(day=TruncDate("created_at")).values("day")
            .annotate(n=Count("id"), net=_net()).order_by("-day"))
    top = (lines.filter(sold).values("item__code", "item__name")
           .annotate(q=Sum("qty"), rev=Sum(rev)).order_by("-rev")[:10])
    return render(request, "report_sales.html", {
        "d_from": d_from, "d_to": d_to, "n_sales": a["n_sales"], "n_returns": a["n_returns"],
        "sales": z(a["sales"]), "returns": z(a["returns"]), "net": z(a["sales"]) - z(a["returns"]),
        "profit": profit, "days": days, "top": top})


@perm_required("reports_view")
def purchases_report(request):
    d_from, d_to = _range(request)
    inv = PurchaseInvoice.objects.filter(created_at__date__gte=d_from, created_at__date__lte=d_to)
    a = inv.aggregate(purchases=Sum("total", filter=Q(is_return=False)), n_purchases=Count("id", filter=Q(is_return=False)),
                      returns=Sum("total", filter=Q(is_return=True)), n_returns=Count("id", filter=Q(is_return=True)))
    by_supplier = inv.values("supplier__name").annotate(n=Count("id"), net=_net()).order_by("-net")
    z = lambda v: v or ZERO  # noqa: E731
    return render(request, "report_purchases.html", {
        "d_from": d_from, "d_to": d_to, "n_purchases": a["n_purchases"], "n_returns": a["n_returns"],
        "purchases": z(a["purchases"]), "returns": z(a["returns"]),
        "net": z(a["purchases"]) - z(a["returns"]), "by_supplier": by_supplier})


@perm_required("reports_view")
def stock_report(request):
    show_all = request.GET.get("all") == "1"
    rows, cost_total, sale_total = [], ZERO, ZERO
    for item in with_stock(Item.objects.filter(is_active=True)).select_related("category").order_by("name"):
        if item.stock == 0 and not show_all:
            continue
        item.cost_value = item.stock * item.cost_price
        item.sale_value = item.stock * item.sale_price
        cost_total += item.cost_value
        sale_total += item.sale_value
        rows.append(item)
    return render(request, "report_stock.html", {
        "rows": rows, "cost_total": cost_total, "sale_total": sale_total, "show_all": show_all})


@perm_required("reports_view")
def statement_report(request):
    d_from, d_to = _range(request)
    sel = request.GET.get("party", "")
    ctx = {"d_from": d_from, "d_to": d_to, "sel": sel, "groups": [
        ("الموردون", [(f"s:{p.pk}", p.name) for p in Supplier.objects.order_by("name")]),
        ("العملاء", [(f"c:{p.pk}", p.name) for p in Customer.objects.order_by("name")])]}
    kind, _, pid = sel.partition(":")
    if pid.isdigit() and kind in ("s", "c"):
        ptype, model = ("supplier", Supplier) if kind == "s" else ("customer", Customer)
        party = model.objects.filter(pk=int(pid)).first()
        if party:
            running, opening, rows = ZERO, None, []
            for at, _order, _id, label, delta in statement(ptype, party.pk):
                day = timezone.localtime(at).date()
                if day > d_to:
                    break
                if day < d_from:
                    running += delta
                    continue
                if opening is None:
                    opening = running
                running += delta
                rows.append({"at": at, "label": label, "delta": delta, "bal": describe(ptype, running)})
            ctx.update(party=party, rows=rows, opening=describe(ptype, running if opening is None else opening),
                       closing=describe(ptype, running))
    return render(request, "report_statement.html", ctx)
