import django.db.models.deletion
from django.db import migrations, models


def link_old_entries(apps, schema_editor):
    """Attach treasury entries that older invoices created to their supplier/customer."""
    Entry = apps.get_model("core", "TreasuryEntry")
    for inv in apps.get_model("core", "PurchaseInvoice").objects.all():
        Entry.objects.filter(ref=f"P-{inv.pk:06d}", category="purchase").update(supplier_id=inv.supplier_id)
    for inv in apps.get_model("core", "SaleInvoice").objects.exclude(customer=None):
        Entry.objects.filter(ref=f"S-{inv.pk:06d}", category="sale").update(customer_id=inv.customer_id)


class Migration(migrations.Migration):
    dependencies = [("core", "0004_treasury")]
    operations = [
        migrations.AddField(
            model_name="treasuryentry", name="supplier",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name="+", to="core.supplier")),
        migrations.AddField(
            model_name="treasuryentry", name="customer",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name="+", to="core.customer")),
        migrations.RunPython(link_old_entries, migrations.RunPython.noop),
    ]
