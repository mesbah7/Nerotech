import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


def _party_fields():
    return [
        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
        ("name", models.CharField(max_length=150, unique=True)),
        ("phone", models.CharField(blank=True, max_length=30)),
    ]


def _invoice_fields():
    return [
        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
        ("note", models.CharField(blank=True, max_length=200)),
        ("total", models.DecimalField(decimal_places=2, default=0, max_digits=14)),
        ("created_at", models.DateTimeField(default=django.utils.timezone.now)),
        ("user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                   related_name="+", to=settings.AUTH_USER_MODEL)),
    ]


def _id():
    return ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID"))


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0002_inventory"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.RemoveField(model_name="item", name="barcode"),
        migrations.RemoveField(model_name="item", name="unit"),
        migrations.RemoveField(model_name="item", name="min_stock"),
        migrations.CreateModel(name="Supplier", fields=_party_fields()),
        migrations.CreateModel(name="Customer", fields=_party_fields()),
        migrations.CreateModel(
            name="PurchaseInvoice",
            fields=_invoice_fields() + [
                ("supplier", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                               related_name="invoices", to="core.supplier")),
            ],
        ),
        migrations.CreateModel(
            name="PurchaseLine",
            fields=[
                _id(),
                ("qty", models.DecimalField(decimal_places=3, max_digits=12)),
                ("cost_price", models.DecimalField(decimal_places=2, max_digits=12)),
                ("sale_price", models.DecimalField(decimal_places=2, max_digits=12)),
                ("invoice", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                              related_name="lines", to="core.purchaseinvoice")),
                ("item", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                           related_name="+", to="core.item")),
            ],
        ),
        migrations.CreateModel(
            name="SaleInvoice",
            fields=_invoice_fields() + [
                ("customer", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                               related_name="invoices", to="core.customer")),
            ],
        ),
        migrations.CreateModel(
            name="SaleLine",
            fields=[
                _id(),
                ("qty", models.DecimalField(decimal_places=3, max_digits=12)),
                ("price", models.DecimalField(decimal_places=2, max_digits=12)),
                ("cost_price", models.DecimalField(decimal_places=2, default=0, max_digits=12)),
                ("invoice", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                              related_name="lines", to="core.saleinvoice")),
                ("item", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                           related_name="+", to="core.item")),
            ],
        ),
    ]
