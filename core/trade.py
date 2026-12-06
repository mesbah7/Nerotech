"""Suppliers, customers, purchase and sale invoices, and the item lookup API."""
import json
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Sum
from urllib.parse import urlencode

from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .config import load_config
from .inventory import with_stock
from .ledger import balances, describe
from .models import (Customer, Item, PurchaseInvoice, PurchaseLine, SaleInvoice, SaleLine,
                     StockMovement, Supplier, TreasuryEntry)
from .permissions import perm_required

QTY = Decimal("0.001")
MONEY = Decimal("0.01")
LIMIT = Decimal("1000000000")


class LineError(Exception):
    pass


def _num(value, places):
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise LineError("في سطر بيانته غير صحيحة.")
    if not d.is_finite() or d < 0 or d >= LIMIT:
        raise LineError("في رقم غير صحيح في الفاتورة.")
    return d.quantize(places)


def _parse_lines(raw):
    try:
        data = json.loads(raw or "[]")
    except ValueError:
        raise LineError("بيانات الفاتورة غير صالحة.")
    if not isinstance(data, list) or not data:
        raise LineError("الفاتورة فاضية. أضف صنف واحد على الأقل.")
    rows = []
    for row in data:
        try:
            item_id = int(row["id"])
        except (KeyError, TypeError, ValueError):
            raise LineError("في سطر بيانته غير صحيحة.")
        qty = _num(row.get("qty", 0), QTY)
        if qty <= 0:
            raise LineError("الكمية لازم تكون أكبر من صفر.")
        rows.append({"id": item_id, "qty": qty, "price": _num(row.get("price", 0), MONEY),
                     "sale": _num(row.get("sale", 0), MONEY)})
    return rows


def _total(rows):
    return sum((r["qty"] * r["price"] for r in rows), Decimal("0")).quantize(MONEY)


def _paid(raw, total, cash_only):
    """Amount paid now. Cash customers must pay in full; credit needs a named party."""
    if cash_only or raw in (None, ""):
        return total
    paid = _num(raw, MONEY)
    if paid > total:
        raise LineError("المدفوع أكبر من إجمالي الفاتورة.")
    return paid


def _check_stock(rows):
    """Refuse to take out more of an item than the stock holds."""
    wanted = {}
    for r in rows:
        wanted[r["id"]] = wanted.get(r["id"], Decimal("0")) + r["qty"]
    for item in with_stock(Item.objects.filter(pk__in=wanted)):
        if item.stock < wanted[item.pk]:
            raise LineError(f"الكمية المتاحة من «{item.name}» هي {item.stock.normalize()} فقط.")


def _load_items(rows, allow_inactive=False):
    items = Item.objects.in_bulk({r["id"] for r in rows})
    for r in rows:
        item = items.get(r["id"])
        if item is None:
            raise LineError("في صنف مش موجود في النظام.")
        if not item.is_active and not allow_inactive:
            raise LineError(f"الصنف «{item.name}» موقوف.")
    return items


def _echo_lines(raw):
    """Lines posted back to the page after an error so the cashier loses nothing."""
    try:
        data = json.loads(raw or "[]")
        return data if isinstance(data, list) else []
    except ValueError:
        return []


def _pk(value):
    return int(value) if str(value or "").isdigit() else None


# ---------- item lookup used by the invoice screens ----------
@login_required
def item_lookup(request):
    u = request.user
    if not any(u.has_perm(f"core.{p}") for p in ("items_view", "sales_add", "purchases_add")):
        return JsonResponse({"items": [], "exact": False}, status=403)
    q = request.GET.get("q", "").strip()
    if not q:
        return JsonResponse({"items": [], "exact": False})
    qs = with_stock(Item.objects.filter(is_active=True)).filter(
        Q(code__iexact=q) | Q(code__icontains=q) | Q(name__icontains=q)).order_by("name")[:20]
    found = list(qs)
    exact = [i for i in found if i.code.lower() == q.lower()]
    chosen = exact or found[:8]
    return JsonResponse({"exact": bool(exact), "items": [
        {"id": i.pk, "code": i.code, "name": i.name, "cost": str(i.cost_price),
         "sale": str(i.sale_price), "stock": str(i.stock.normalize() if i.stock else 0)} for i in chosen]})


# ---------- suppliers / customers ----------
def _parties(request, model, kind, title):
    if not request.user.has_perm(f"core.{kind}_view"):
        return render(request, "403.html", status=403)
    if request.method == "POST":
        if not request.user.has_perm(f"core.{kind}_add"):
            return render(request, "403.html", status=403)
        name = request.POST.get("name", "").strip()
        if name:
            _, created = model.objects.get_or_create(
                name=name, defaults={"phone": request.POST.get("phone", "").strip()[:30]})
            if not created:
                messages.warning(request, "الاسم ده موجود قبل كده.")
        return redirect(request.path)
    ptype = "supplier" if model is Supplier else "customer"
    bal = balances(ptype)
    rows = list(model.objects.order_by("name"))
    for r in rows:
        r.balance_text = describe(ptype, bal.get(r.pk, 0))
    return render(request, "parties.html", {"title": title, "rows": rows})


@login_required
def suppliers(request):
    return _parties(request, Supplier, "suppliers", "الموردون")


@login_required
def customers(request):
    return _parties(request, Customer, "customers", "العملاء")


# ---------- invoices ----------
def _sale_party(raw):
    """Sale party value: "c:<id>" customer, "s:<id>" supplier, "" cash customer."""
    kind, _, pid = (raw or "").partition(":")
    if pid.isdigit() and kind == "c":
        return Customer.objects.filter(pk=int(pid)).first(), None
    if pid.isdigit() and kind == "s":
        return None, Supplier.objects.filter(pk=int(pid)).first()
    return None, None


def _invoice_screen(request, mode, parties):
    return {"mode": mode, "parties": parties, "party_id": "", "note": "", "initial": [], "paid": ""}


def _purchase_flow(request, is_return):
    ctx = _invoice_screen(request, "purchase", Supplier.objects.order_by("name"))
    ctx["groups"] = [("", [(str(p.pk), p.name) for p in ctx["parties"]])]
    ctx["is_return"] = is_return
    label = "مردود شراء" if is_return else "فاتورة شراء"
    if request.method == "POST":
        raw = request.POST.get("lines", "")
        ctx.update(initial=_echo_lines(raw), note=request.POST.get("note", ""),
                   party_id=request.POST.get("party", ""), paid=request.POST.get("paid", ""))
        try:
            supplier = Supplier.objects.filter(pk=_pk(request.POST.get("party"))).first()
            if supplier is None:
                raise LineError("اختر المورد.")
            rows = _parse_lines(raw)
            items = _load_items(rows, allow_inactive=is_return)
            total = _total(rows)
            paid = _paid(request.POST.get("paid"), total, False)
            with transaction.atomic():
                if is_return:
                    _check_stock(rows)  # we can only send back what we hold
                inv = PurchaseInvoice.objects.create(supplier=supplier, user=request.user, is_return=is_return,
                                                     note=request.POST.get("note", "").strip()[:200])
                for r in rows:
                    item = items[r["id"]]
                    PurchaseLine.objects.create(invoice=inv, item=item, qty=r["qty"],
                                                cost_price=r["price"], sale_price=r["sale"])
                    StockMovement.objects.create(item=item, kind="return_out" if is_return else "purchase",
                                                 qty=-r["qty"] if is_return else r["qty"], user=request.user,
                                                 note=f"{label} {inv.number}")
                    if not is_return:
                        item.cost_price = r["price"]
                        if r["sale"] > 0:
                            item.sale_price = r["sale"]
                        item.save(update_fields=["cost_price", "sale_price"])
                inv.total = total
                inv.save(update_fields=["total"])
                if paid > 0:  # a purchase pays money out, a return takes money back in
                    TreasuryEntry.objects.create(kind="deposit" if is_return else "withdraw", category="purchase",
                                                 amount=paid, ref=inv.number, supplier=supplier,
                                                 note=f"{label} {inv.number}", user=request.user)
            messages.success(request, f"تم حفظ {label} {inv.number}.")
            return redirect("purchase_detail", pk=inv.pk)
        except LineError as exc:
            messages.error(request, str(exc))
    return render(request, "invoice_form.html", ctx)


def _sale_flow(request, is_return):
    ctx = _invoice_screen(request, "sale", Customer.objects.order_by("name"))
    ctx["groups"] = [
        ("العملاء", [(f"c:{p.pk}", p.name) for p in ctx["parties"]]),
        ("الموردون (بيع لمورد)", [(f"s:{p.pk}", p.name) for p in Supplier.objects.order_by("name")]),
    ]
    ctx["is_return"] = is_return
    label = "مردود بيع" if is_return else "فاتورة بيع"
    if request.method == "POST":
        raw = request.POST.get("lines", "")
        ctx.update(initial=_echo_lines(raw), note=request.POST.get("note", ""),
                   party_id=request.POST.get("party", ""), paid=request.POST.get("paid", ""))
        try:
            party_raw = request.POST.get("party", "")
            customer, supplier = _sale_party(party_raw)
            if party_raw and customer is None and supplier is None:
                raise LineError("العميل أو المورد المختار غير موجود.")
            rows = _parse_lines(raw)
            items = _load_items(rows, allow_inactive=is_return)
            total = _total(rows)
            paid = _paid(request.POST.get("paid"), total, customer is None and supplier is None)
            with transaction.atomic():
                if not is_return:
                    _check_stock(rows)
                inv = SaleInvoice.objects.create(customer=customer, supplier=supplier, user=request.user,
                                                 is_return=is_return, note=request.POST.get("note", "").strip()[:200])
                for r in rows:
                    item = items[r["id"]]
                    SaleLine.objects.create(invoice=inv, item=item, qty=r["qty"], price=r["price"],
                                            cost_price=item.cost_price)
                    StockMovement.objects.create(item=item, kind="return_in" if is_return else "sale",
                                                 qty=r["qty"] if is_return else -r["qty"], user=request.user,
                                                 note=f"{label} {inv.number}")
                inv.total = total
                inv.save(update_fields=["total"])
                if paid > 0:  # a sale takes money in, a return refunds money out
                    TreasuryEntry.objects.create(kind="withdraw" if is_return else "deposit", category="sale",
                                                 amount=paid, ref=inv.number, customer=customer, supplier=supplier,
                                                 note=f"{label} {inv.number}", user=request.user)
            messages.success(request, f"تم حفظ {label} {inv.number}.")
            return redirect("sale_detail", pk=inv.pk)
        except LineError as exc:
            messages.error(request, str(exc))
    return render(request, "invoice_form.html", ctx)


@perm_required("purchases_add")
def purchase_create(request):
    return _purchase_flow(request, False)


@perm_required("purchases_add")
def purchase_return_create(request):
    return _purchase_flow(request, True)


@perm_required("sales_add")
def sale_create(request):
    return _sale_flow(request, False)


@perm_required("sales_add")
def sale_return_create(request):
    return _sale_flow(request, True)


def _list(request, qs, mode):
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    return render(request, "invoice_list.html", {"page": page, "mode": mode})


@perm_required("purchases_view")
def purchases(request):
    return _list(request, PurchaseInvoice.objects.select_related("supplier", "user").order_by("-id"), "purchase")


@perm_required("sales_view")
def sales(request):
    return _list(request, SaleInvoice.objects.select_related("customer", "supplier", "user").order_by("-id"), "sale")


def _sale_party_name(inv):
    if inv.customer:
        return inv.customer.name
    return f"{inv.supplier.name} (مورد)" if inv.supplier else "عميل نقدي"


def _paid_info(inv, category):
    paid = TreasuryEntry.objects.filter(ref=inv.number, category=category).aggregate(s=Sum("amount"))["s"] or Decimal("0")
    return {"paid": paid, "remaining": inv.total - paid}


@perm_required("purchases_view")
def purchase_detail(request, pk):
    inv = get_object_or_404(PurchaseInvoice.objects.select_related("supplier", "user"), pk=pk)
    qty_by_item = {}
    for line in inv.lines.all():
        qty_by_item[line.item_id] = qty_by_item.get(line.item_id, Decimal("0")) + line.qty
    label_params = [("p", i) for i in qty_by_item] + [(f"c{i}", max(1, int(q))) for i, q in qty_by_item.items()]
    return render(request, "invoice_detail.html", {
        "labels_url": reverse("labels") + "?" + urlencode(label_params),
        "mode": "purchase", "inv": inv, "party": inv.supplier.name,
        "lines": inv.lines.select_related("item"), "can_print": request.user.has_perm("core.purchases_print"),
        **_paid_info(inv, "purchase")})


@perm_required("sales_view")
def sale_detail(request, pk):
    inv = get_object_or_404(SaleInvoice.objects.select_related("customer", "supplier", "user"), pk=pk)
    return render(request, "invoice_detail.html", {
        "mode": "sale", "inv": inv, "party": _sale_party_name(inv),
        "lines": inv.lines.select_related("item"), "can_print": request.user.has_perm("core.sales_print"),
        **_paid_info(inv, "sale")})


@perm_required("sales_print")
def sale_receipt(request, pk):
    inv = get_object_or_404(SaleInvoice.objects.select_related("customer", "supplier", "user"), pk=pk)
    return render(request, "sale_receipt.html", {
        "inv": inv, "lines": inv.lines.select_related("item"),
        "store_name": load_config().get("store_name", "نيروتك"),
        "party": inv.customer.name if inv.customer else (inv.supplier.name if inv.supplier else ""), **_paid_info(inv, "sale")})
