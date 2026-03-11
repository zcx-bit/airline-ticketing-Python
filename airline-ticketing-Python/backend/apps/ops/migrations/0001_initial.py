# Generated manually for the ops console app.
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name='OpsUser',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('username', models.CharField(db_index=True, max_length=64, unique=True)),
                ('password_hash', models.CharField(max_length=255)),
                ('display_name', models.CharField(blank=True, default='', max_length=64)),
                ('role', models.CharField(choices=[('SUPERADMIN', 'Super Admin'), ('OPERATOR', 'Operator'), ('ANALYST', 'Analyst')], default='SUPERADMIN', max_length=16)),
                ('is_active', models.BooleanField(default=True)),
                ('last_login_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'db_table': 'ops_user',
            },
        ),
        migrations.AddIndex(
            model_name='opsuser',
            index=models.Index(fields=['role', 'is_active'], name='ops_user_role_5157d3_idx'),
        ),
    ]
