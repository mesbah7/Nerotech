from pathlib import Path

from django import forms
from django.contrib.auth import get_user_model

User = get_user_model()
LTR = {"class": "ltr", "autocomplete": "off"}
MIN_PASSWORD = 4


def _clean_path(value: str) -> str:
    return value.strip().strip('"').strip("'")


class SetupForm(forms.Form):
    data_dir = forms.CharField(label="مكان حفظ ملف البيانات", widget=forms.TextInput(attrs=LTR))
    backup_dir = forms.CharField(label="مكان النسخة الاحتياطية", widget=forms.TextInput(attrs=LTR))
    full_name = forms.CharField(label="اسم المدير", max_length=150)
    username = forms.CharField(label="اسم المستخدم", max_length=150, widget=forms.TextInput(attrs=LTR))
    password = forms.CharField(label="كلمة المرور", widget=forms.PasswordInput(attrs=LTR))
    password2 = forms.CharField(label="تأكيد كلمة المرور", widget=forms.PasswordInput(attrs=LTR))

    def clean(self):
        d = super().clean()
        a, b = d.get("data_dir"), d.get("backup_dir")
        if a and b:
            pa, pb = Path(_clean_path(a)), Path(_clean_path(b))
            if pa.resolve() == pb.resolve():
                self.add_error("backup_dir", "مكان النسخة الاحتياطية لازم يكون مختلف عن مكان البيانات.")
            else:
                for field, p in (("data_dir", pa), ("backup_dir", pb)):
                    try:
                        p.mkdir(parents=True, exist_ok=True)
                        probe = p / ".nerotech_write_test"
                        probe.write_text("ok")
                        probe.unlink()
                    except OSError:
                        self.add_error(field, "المسار ده غير موجود أو مش مسموح الكتابة فيه.")
                d["data_dir"], d["backup_dir"] = str(pa), str(pb)
        p1, p2 = d.get("password"), d.get("password2")
        if p1 and len(p1) < MIN_PASSWORD:
            self.add_error("password", f"كلمة المرور لازم تكون {MIN_PASSWORD} حروف أو أرقام على الأقل.")
        elif p1 and p2 and p1 != p2:
            self.add_error("password2", "كلمتا المرور غير متطابقتين.")
        return d


class UserForm(forms.Form):
    username = forms.CharField(label="اسم المستخدم", max_length=150, widget=forms.TextInput(attrs=LTR))
    full_name = forms.CharField(label="الاسم", max_length=150, required=False)
    password = forms.CharField(label="كلمة المرور", required=False, widget=forms.PasswordInput(attrs=LTR))
    is_admin = forms.BooleanField(label="مدير النظام (كل الصلاحيات)", required=False)
    is_active = forms.BooleanField(label="الحساب مفعّل", required=False)

    def __init__(self, *args, user_obj=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user_obj = user_obj

    def clean_username(self):
        name = self.cleaned_data["username"].strip()
        qs = User.objects.filter(username__iexact=name)
        if self.user_obj:
            qs = qs.exclude(pk=self.user_obj.pk)
        if qs.exists():
            raise forms.ValidationError("اسم المستخدم ده مستخدم قبل كده.")
        return name

    def clean(self):
        d = super().clean()
        pw = d.get("password")
        if not self.user_obj and not pw:
            self.add_error("password", "كلمة المرور مطلوبة للمستخدم الجديد.")
        elif pw and len(pw) < MIN_PASSWORD:
            self.add_error("password", f"كلمة المرور لازم تكون {MIN_PASSWORD} حروف أو أرقام على الأقل.")
        return d


from decimal import Decimal  # noqa: E402

from .models import Item  # noqa: E402


class ItemForm(forms.ModelForm):
    class Meta:
        model = Item
        fields = ["code", "name", "category", "is_active"]
        labels = {"code": "كود الصنف (الباركود)", "name": "اسم الصنف",
                  "category": "التصنيف", "is_active": "الصنف نشط"}
        widgets = {"code": forms.TextInput(attrs={**LTR, "autofocus": True})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].empty_label = "بدون تصنيف"

    def clean_code(self):
        return self.cleaned_data["code"].strip()


class AdjustForm(forms.Form):
    mode = forms.ChoiceField(label="نوع التسوية", choices=[
        ("count", "جرد: الكمية الفعلية الموجودة"),
        ("in", "إضافة كمية للمخزون"),
        ("out", "خصم كمية من المخزون")])
    qty = forms.DecimalField(label="الكمية", min_value=Decimal("0"), max_digits=12, decimal_places=3)
    note = forms.CharField(label="ملاحظة", max_length=200, required=False)


from .ledger import balances, describe  # noqa: E402
from .models import Customer, Supplier, TREASURY_CATEGORIES, TreasuryEntry  # noqa: E402


class TreasuryForm(forms.ModelForm):
    party = forms.ChoiceField(label="الجهة (مورد / عميل)", required=False)
    field_order = ["kind", "party", "category", "amount", "note"]

    class Meta:
        model = TreasuryEntry
        fields = ["kind", "category", "amount", "note"]
        labels = {"kind": "نوع الحركة", "category": "البند", "amount": "المبلغ", "note": "البيان"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["kind"].choices = [("deposit", "إيداع (دخول للخزينة)"), ("withdraw", "صرف (خروج من الخزينة)")]
        self.fields["category"].choices = [c for c in TREASURY_CATEGORIES if c[0] not in ("sale", "purchase")]
        sup, cus = balances("supplier"), balances("customer")
        self.fields["party"].choices = [
            ("", "بدون مورد أو عميل"),
            ("الموردون", [(f"s:{p.pk}", f"{p.name} ({describe('supplier', sup.get(p.pk, 0))})")
                          for p in Supplier.objects.order_by("name")]),
            ("العملاء", [(f"c:{p.pk}", f"{p.name} ({describe('customer', cus.get(p.pk, 0))})")
                         for p in Customer.objects.order_by("name")]),
        ]
        self.fields["note"].widget.attrs["placeholder"] = "البيان (اختياري)"
        for f in self.fields.values():
            f.widget.attrs["aria-label"] = f.label

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError("المبلغ لازم يكون أكبر من صفر.")
        return amount
