import uuid

from django.conf import settings
from django.db import models


class Product(models.TextChoices):
    IPHONE = "iPhone"
    MACBOOK_PRO = "Macbook Pro"
    MACBOOK_AIR = "Macbook Air"
    IMAC = "iMac"
    IPAD = "iPad"


class Status(models.TextChoices):
    NEW = "new"
    OPEN = "open"
    CLOSED = "closed"


class Ticket(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    # Deleting a customer deletes their tickets (and, through the ticket, the notes)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tickets"
    )
    product = models.CharField(max_length=20, choices=Product.choices)
    description = models.TextField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        # id as tie-breaker: a stable order even for equal timestamps
        ordering = ["created_at", "id"]
        indexes = [
            # GET /api/tickets: the tickets of one user, in time order
            models.Index(fields=["user", "created_at"], name="ticket_user_created_idx"),
        ]
        # The database itself refuses bad values, also from the admin or a script
        constraints = [
            models.CheckConstraint(
                condition=models.Q(product__in=Product.values), name="ticket_product_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=Status.values), name="ticket_status_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(description__regex=r"\S"), name="ticket_description_not_blank"
            ),
        ]

    def __str__(self):
        return f"{self.product} ({self.status}) - {self.id}"


class Note(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="notes")
    # RESTRICT: deleting a customer still works (their notes go with their tickets),
    # but a staff user who wrote notes on other tickets cannot be deleted. Staff
    # users are deactivated instead (is_active = False), see the README.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.RESTRICT, related_name="notes"
    )
    text = models.TextField()
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            # GET /api/tickets/<id>/notes
            models.Index(fields=["ticket", "created_at"], name="note_ticket_created_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(text__regex=r"\S"), name="note_text_not_blank"
            ),
        ]

    def __str__(self):
        return f"Note {self.id} on ticket {self.ticket_id}"
