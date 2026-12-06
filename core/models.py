from django.conf import settings
from django.db import models
from django.utils import timezone

from .perm_defs import PERMISSIONS

MOVEMENT_KINDS = [
    ("opening", "رصيد افتتاحي"),
    ("purchase", "شراء"),
    ("sale", "بيع"),
    ("return_in", "مردود بيع"),
    ("return_out", "مردود شراء"),
    ("adjust", "تسوية جرد"),
]


class AppPermission(models.Model):
    """Holds the permission list only; it has no table."""

    class Meta:
        managed = False
        default_permissions = ()
        permissions = PERMISSIONS


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name


class Item(models.Model):
    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=200)
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.SET_NULL)
    cost_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    sale_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class StockMovement(models.Model):
    """Every change in stock is a signed row here; the balance is their sum."""

    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="movements")
    kind = models.CharField(max_length=12, choices=MOVEMENT_KINDS)
    qty = models.DecimalField(max_digits=12, decimal_places=3)
    note = models.CharField(max_length=200, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)


class Party(models.Model):
    name = models.CharField(max_length=150, unique=True)
    phone = models.CharField(max_length=30, blank=True)

    class Meta:
        abstract = True

    def __str__(self):
        return self.name


class Supplier(Party):
    pass


class Customer(Party):
    pass


class PurchaseInvoice(models.Model):
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="invoices")
    note = models.CharField(max_length=200, blank=True)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    is_return = models.BooleanField(default=False)

    @property
    def number(self):
        return f"{'PR' if self.is_return else 'P'}-{self.pk:06d}"


class PurchaseLine(models.Model):
    invoice = models.ForeignKey(PurchaseInvoice, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="+")
    qty = models.DecimalField(max_digits=12, decimal_places=3)
    cost_price = models.DecimalField(max_digits=12, decimal_places=2)
    sale_price = models.DecimalField(max_digits=12, decimal_places=2)

    @property
    def line_total(self):
        return self.qty * self.cost_price


class SaleInvoice(models.Model):
    customer = models.ForeignKey(Customer, null=True, blank=True, on_delete=models.PROTECT,
                                 related_name="invoices")
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.PROTECT,
                                 related_name="sales")
    note = models.CharField(max_length=200, blank=True)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)
    is_return = models.BooleanField(default=False)

    @property
    def number(self):
        return f"{'SR' if self.is_return else 'S'}-{self.pk:06d}"


class SaleLine(models.Model):
    invoice = models.ForeignKey(SaleInvoice, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="+")
    qty = models.DecimalField(max_digits=12, decimal_places=3)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    cost_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    @property
    def line_total(self):
        return self.qty * self.price


TREASURY_KINDS = [("deposit", "إيداع"), ("withdraw", "صرف")]
TREASURY_CATEGORIES = [
    ("sale", "مبيعات"), ("purchase", "مشتريات"), ("expense", "مصروفات"),
    ("salary", "مرتبات"), ("capital", "رأس مال"), ("other", "أخرى"),
]


class TreasuryEntry(models.Model):
    """One cash movement. `ref` is set for entries created automatically by an invoice."""

    kind = models.CharField(max_length=8, choices=TREASURY_KINDS)
    category = models.CharField(max_length=10, choices=TREASURY_CATEGORIES, default="other")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    note = models.CharField(max_length=200, blank=True)
    ref = models.CharField(max_length=30, blank=True)
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    customer = models.ForeignKey(Customer, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)


EMPLOYEE_KINDS = [
    ("base", "المرتب الأساسي"), ("bonus", "مكافأة"), ("deduction", "خصم"),
    ("advance", "سلفة"), ("salary", "صرف مرتب"),
]


class Employee(models.Model):
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30, blank=True)
    job_title = models.CharField(max_length=100, blank=True)
    base_salary = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    hire_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class EmployeeTxn(models.Model):
    """One payroll row for a month. Advances and salary payments also leave the treasury."""

    employee = models.ForeignKey(Employee, on_delete=models.PROTECT, related_name="txns")
    kind = models.CharField(max_length=10, choices=EMPLOYEE_KINDS)
    month = models.DateField()  # always the 1st of the payroll month
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    note = models.CharField(max_length=200, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(default=timezone.now)

    @property
    def ref(self):
        return f"EM-{self.pk:06d}"


class RecoveryKey(models.Model):
    """Hash of the user's one-time recovery code (used to reset a forgotten password)."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recovery")
    code_hash = models.CharField(max_length=128)
    failed = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
