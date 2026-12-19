from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("accounts", "0004_api_grant")]

    operations = [migrations.CreateModel(
        name="PrivilegedFactor",
        fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("encrypted_secret", models.CharField(max_length=256)),
            ("last_step", models.BigIntegerField(default=-1)),
            ("recovery_hashes", models.JSONField(default=list)),
            ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
        ],
    )]
