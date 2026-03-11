from __future__ import annotations

from django.db import models


class Member(models.Model):
    """A lightweight principal.

    We intentionally do NOT use Django's built-in User model for Milestone 0.
    This keeps the code close to the provided Java demo where `member` is a simple table.

    NOTE: For production, you may want a custom AUTH_USER_MODEL.
    """

    mobile = models.CharField(max_length=32, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "member"

    def __str__(self) -> str:
        return f"Member<{self.id}:{self.mobile}>"

    @property
    def is_authenticated(self) -> bool:  # DRF expects this
        return True


class PassengerType(models.TextChoices):
    ADULT = "ADULT", "Adult"
    CHILD = "CHILD", "Child"


class Passenger(models.Model):
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="passengers")

    name = models.CharField(max_length=64)
    id_card = models.CharField(max_length=32)
    passenger_type = models.CharField(
        max_length=16, choices=PassengerType.choices, default=PassengerType.ADULT
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "passenger"
        indexes = [
            models.Index(fields=["member_id"]),
        ]

    def __str__(self) -> str:
        return f"Passenger<{self.id}:{self.name}>"

