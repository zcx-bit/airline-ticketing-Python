from __future__ import annotations

from django.contrib.auth.hashers import check_password, make_password
from django.db import models


class OpsRole(models.TextChoices):
    SUPERADMIN = "SUPERADMIN", "Super Admin"
    OPERATOR = "OPERATOR", "Operator"
    ANALYST = "ANALYST", "Analyst"


class OpsUser(models.Model):
    username = models.CharField(max_length=64, unique=True, db_index=True)
    password_hash = models.CharField(max_length=255)
    display_name = models.CharField(max_length=64, blank=True, default="")
    role = models.CharField(max_length=16, choices=OpsRole.choices, default=OpsRole.SUPERADMIN)
    is_active = models.BooleanField(default=True)
    last_login_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ops_user"
        indexes = [
            models.Index(fields=["role", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"OpsUser<{self.username}>"

    @property
    def is_authenticated(self) -> bool:
        return True

    def set_password(self, raw_password: str) -> None:
        self.password_hash = make_password(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password(raw_password, self.password_hash)
