from datetime import date
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .models import EMPLOYEE_KINDS, Employee, EmployeeTxn, TreasuryEntry
from .permissions import perm_required

ZERO = Decimal("0")
KIND_LABELS = dict(EMPLOYEE_KINDS)


class EmployeeForm(forms.ModelForm):
    class Meta:
        model = Employee
        fields = ["name", "phone", "job_title", "base_salary", "hire_date", "is_active"]
        labels = {"name": "الاسم", "phone": "التليفون", "job_title": "الوظيفة",
                  "base_salary": "المرتب الشهري", "hire_date": "تاريخ التعيين", "is_active": "على رأس العمل"}
        widgets = {"hire_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def clean_base_salary(self):
        value = self.cleaned_data["base_salary"]
        if value < 0:
            raise forms.ValidationError("المرتب لا يمكن أن يكون سالب.")
        return value


class TxnForm(forms.Form):
    kind = forms.ChoiceField(label="النوع", choices=[c for c in EMPLOYEE_KINDS if c[0] != "base"])
    amount = forms.DecimalField(label="المبلغ", min_value=Decimal("0.01"), max_digits=12, decimal_places=2)
    note = forms.CharField(label="البيان", max_length=200, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["note"].widget.attrs["placeholder"] = "البيان (اختياري)"
        for f in self.fields.values():
            f.widget.attrs["aria-label"] = f.label


def _month(value):
    try:
        d = date.fromisoformat((value or "") + "-01")
    except ValueError:
        d = timezone.localdate()
    return d.replace(day=1)


def _totals(month):
    """{employee id: {kind: amount}} for one payroll month."""
    out = {}
    for row in EmployeeTxn.objects.filter(month=month).values("employee", "kind").annotate(s=Sum("amount")):
        out.setdefault(row["employee"], {})[row["kind"]] = row["s"]
    return out


def _summary(emp, totals):
    t = totals or {}
    base = t["base"] if "base" in t else emp.base_salary  # frozen once the month has activity
    bonus, ded = t.get("bonus", ZERO), t.get("deduction", ZERO)
    adv, paid = t.get("advance", ZERO), t.get("salary", ZERO)
    return {"base": base, "bonus": bonus, "deduction": ded, "advance": adv, "paid": paid,
            "due": base + bonus - ded - adv - paid}


@perm_required("employees_view")
def employees(request):
    form = EmployeeForm()
    if request.method == "POST":
        if not request.user.has_perm("core.employees_add"):
            return render(request, "403.html", status=403)
        form = EmployeeForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "تم إضافة الموظف.")
            return redirect("employees")
    rows = Employee.objects.order_by("-is_active", "name")
    return render(request, "employees.html", {"form": form, "rows": rows})


@perm_required("employees_change")
def employee_edit(request, pk):
    emp = get_object_or_404(Employee, pk=pk)
    form = EmployeeForm(request.POST or None, instance=emp)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "تم حفظ بيانات الموظف. التعديل في المرتب بيسري على الشهور اللي لسه مفيهاش حركات.")
        return redirect("employees")
    return render(request, "employee_form.html", {"form": form, "emp": emp})


@perm_required("employees_view")
def payroll(request):
    month = _month(request.GET.get("month"))
    totals = _totals(month)
    rows, grand = [], {"base": ZERO, "bonus": ZERO, "deduction": ZERO, "advance": ZERO, "paid": ZERO, "due": ZERO}
    for emp in Employee.objects.filter(is_active=True).order_by("name"):
        s = _summary(emp, totals.get(emp.pk))
        rows.append({"emp": emp, **s})
        for k in grand:
            grand[k] += s[k]
    return render(request, "payroll.html", {"month": month, "rows": rows, "grand": grand})


@perm_required("employees_view")
def employee_month(request, pk):
    emp = get_object_or_404(Employee, pk=pk)
    month = _month(request.GET.get("month") or request.POST.get("month"))
    here = f"{request.path}?month={month:%Y-%m}"
    form = TxnForm()

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "delete":
            if not request.user.has_perm("core.employees_delete"):
                return render(request, "403.html", status=403)
            tid = request.POST.get("id", "")
            txn = EmployeeTxn.objects.filter(pk=int(tid), employee=emp).exclude(kind="base").first() if tid.isdigit() else None
            if txn:
                with transaction.atomic():
                    TreasuryEntry.objects.filter(ref=txn.ref).delete()
                    txn.delete()
                messages.success(request, "تم حذف الحركة.")
            return redirect(here)
        if not request.user.has_perm("core.employees_add"):
            return render(request, "403.html", status=403)
        form = TxnForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            due = _summary(emp, _totals(month).get(emp.pk))["due"]
            if d["kind"] == "salary" and d["amount"] > due:
                form.add_error("amount", f"المبلغ أكبر من المستحق ({due:.2f}). لو عايز تدفع زيادة سجلها سلفة.")
            else:
                with transaction.atomic():
                    if not EmployeeTxn.objects.filter(employee=emp, month=month, kind="base").exists():
                        EmployeeTxn.objects.create(employee=emp, month=month, kind="base",
                                                   amount=emp.base_salary, user=request.user)
                    txn = EmployeeTxn.objects.create(employee=emp, month=month, kind=d["kind"], amount=d["amount"],
                                                     note=d["note"], user=request.user)
                    if d["kind"] in ("advance", "salary"):  # cash leaves the treasury
                        TreasuryEntry.objects.create(
                            kind="withdraw", category="salary", amount=d["amount"], ref=txn.ref, user=request.user,
                            note=f"{KIND_LABELS[d['kind']]} {emp.name} {month:%Y-%m}")
                messages.success(request, "تم تسجيل الحركة.")
                return redirect(here)

    summary = _summary(emp, _totals(month).get(emp.pk))
    if not form.is_bound:
        form = TxnForm(initial={"kind": "salary", "amount": max(summary["due"], ZERO)})
    txns = emp.txns.filter(month=month).select_related("user").order_by("created_at", "id")
    return render(request, "employee_month.html", {
        "emp": emp, "month": month, "summary": summary, "form": form, "txns": txns})
