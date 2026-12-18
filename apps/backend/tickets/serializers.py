from rest_framework import serializers

from tickets.models import Note, Product, Status, Ticket

# The JSON keeps the camelCase names of the old API (createdAt, isStaff), so the
# frontend did not have to change; the database columns are snake_case.


class TicketSerializer(serializers.ModelSerializer):
    createdAt = serializers.DateTimeField(source="created_at", read_only=True)
    updatedAt = serializers.DateTimeField(source="updated_at", read_only=True)

    class Meta:
        model = Ticket
        fields = ["id", "user", "product", "description", "status", "createdAt", "updatedAt"]
        read_only_fields = fields


class TicketWriteSerializer(serializers.Serializer):
    """Create (product + description) and update (product, description, status).

    Only these fields can be written: anything else in the body (user, id, ...)
    is ignored, so a client cannot move a ticket to another user (old bug 5).
    """

    product = serializers.ChoiceField(
        choices=Product.choices,
        error_messages={"invalid_choice": "Please select a valid product"},
    )
    description = serializers.CharField(
        error_messages={
            "blank": "Please enter a description of the issue",
            "required": "Please enter a description of the issue",
        },
    )
    status = serializers.ChoiceField(
        choices=Status.choices,
        required=False,
        error_messages={"invalid_choice": "Please select a valid status"},
    )


class NoteSerializer(serializers.ModelSerializer):
    isStaff = serializers.BooleanField(source="is_staff", read_only=True)
    createdAt = serializers.DateTimeField(source="created_at", read_only=True)
    updatedAt = serializers.DateTimeField(source="updated_at", read_only=True)

    class Meta:
        model = Note
        fields = ["id", "user", "ticket", "text", "isStaff", "createdAt", "updatedAt"]
        read_only_fields = ["id", "user", "ticket"]
        extra_kwargs = {
            "text": {
                "error_messages": {
                    "blank": "Please add some text",
                    "required": "Please add some text",
                }
            }
        }
