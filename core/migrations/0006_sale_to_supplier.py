import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0005_party_ledger")]
    operations = [
        migrations.AddField(
            model_name="saleinvoice", name="supplier",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name="sales", to="core.supplier")),
    ]
