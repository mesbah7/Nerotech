from decimal import Decimal

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render

from .barcode import barcode_svg
from .forms import AdjustForm, ItemForm
from .models import Category, Item, StockMovement
from .permissions import perm_required

_DEC = DecimalField(max_digits=14, decimal_places=3)


def with_stock(qs=None):
    """Items annotated with `stock` = sum of all their movements."""
    qs = Item.objects.all() if qs is None else qs
    return qs.annotate(stock=Coalesce(Sum("movements__qty"), Value(Decimal("0"), output_field=_DEC),
                                      output_field=_DEC))


@perm_required("items_view")
def items_list(request):
    qs = with_stock().select_related("category").order_by("name")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(code__icontains=q))
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    return render(request, "items.html", {"page": page, "q": q})


def _save_item(request, item):
    initial = {"code": request.GET.get("code", "")} if item is None else None
    form = ItemForm(request.POST or None, instance=item, initial=initial)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        messages.success(request, "تم حفظ الصنف.")
        return redirect("item_card", pk=obj.pk)
    return render(request, "item_form.html", {"form": form, "item": item})


@perm_required("items_add")
def item_create(request):
    return _save_item(request, None)


@perm_required("items_change")
def item_edit(request, pk):
    return _save_item(request, get_object_or_404(Item, pk=pk))


@perm_required("items_view")
def item_card(request, pk):
    item = get_object_or_404(with_stock().select_related("category"), pk=pk)
    moves = list(item.movements.select_related("user").order_by("created_at", "id"))
    balance = Decimal("0")
    for m in moves:
        balance += m.qty
        m.balance = balance
    moves.reverse()  # newest first
    return render(request, "item_card.html", {"item": item, "moves": moves[:200], "total": len(moves)})


@perm_required("items_change")
def item_adjust(request, pk):
    item = get_object_or_404(with_stock(), pk=pk)
    form = AdjustForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        delta = {"in": d["qty"], "out": -d["qty"], "count": d["qty"] - item.stock}[d["mode"]]
        if delta == 0:
            messages.info(request, "الرصيد مطابق، مفيش تغيير.")
        else:
            StockMovement.objects.create(item=item, kind="adjust", qty=delta,
                                         note=d["note"] or "تسوية جرد", user=request.user)
            messages.success(request, "تم تسجيل التسوية.")
        return redirect("item_card", pk=item.pk)
    return render(request, "item_adjust.html", {"form": form, "item": item})


@perm_required("items_view")
def categories(request):
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "add" and request.user.has_perm("core.items_add"):
            name = request.POST.get("name", "").strip()
            if name:
                Category.objects.get_or_create(name=name)
        elif action == "delete" and request.user.has_perm("core.items_delete"):
            cid = request.POST.get("id", "")
            if cid.isdigit():
                Category.objects.filter(pk=int(cid)).delete()
        return redirect("categories")
    cats = Category.objects.annotate(n=Count("item")).order_by("name")
    return render(request, "categories.html", {"cats": cats})


@perm_required("items_print")
def labels(request):
    """50x30mm barcode labels: ?p=<item id>&p=...&c<id>=<copies>&price=1"""
    pks = [int(x) for x in request.GET.getlist("p") if x.isdigit()][:50]
    items = Item.objects.in_bulk(pks)
    entries, seen = [], set()
    for pk in pks:
        item = items.get(pk)
        if item is None or pk in seen:
            continue
        seen.add(pk)
        raw = request.GET.get(f"c{pk}", "1")
        copies = max(1, min(int(raw) if raw.isdigit() else 1, 500))
        entries.append({"item": item, "copies": copies, "range": range(copies), "svg": barcode_svg(item.code)})
    return render(request, "labels.html", {
        "entries": entries, "show_price": request.GET.get("price") == "1",
        "total": sum(e["copies"] for e in entries)})
