from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0006_sale_to_supplier")]
    operations = [
        migrations.AddField(model_name="purchaseinvoice", name="is_return",
                            field=models.BooleanField(default=False)),
        migrations.AddField(model_name="saleinvoice", name="is_return",
                            field=models.BooleanField(default=False)),
    ]
