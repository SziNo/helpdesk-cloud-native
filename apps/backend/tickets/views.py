import uuid

from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.serializers import as_dict
from tickets.models import Note, Status, Ticket
from tickets.serializers import NoteSerializer, TicketSerializer, TicketWriteSerializer


def get_own_ticket(request, ticket_id):
    """The ticket if it exists AND belongs to the user, else 404.

    Another user's ticket also gets 404 (not 401 / 403): the answer does not
    reveal that a ticket with this id exists.
    """
    try:
        return Ticket.objects.get(pk=uuid.UUID(ticket_id), user=request.user)
    except (ValueError, Ticket.DoesNotExist) as error:
        raise NotFound("Ticket not found") from error


class TicketListView(APIView):
    """GET / POST /api/tickets"""

    def get(self, request):
        tickets = Ticket.objects.filter(user=request.user)
        return Response(TicketSerializer(tickets, many=True).data)

    def post(self, request):
        data = as_dict(request.data)
        if not data.get("product") or not data.get("description"):
            raise ValidationError("Please add a product and description")

        serializer = TicketWriteSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        ticket = Ticket.objects.create(
            user=request.user,
            product=serializer.validated_data["product"],
            description=serializer.validated_data["description"],
            # A new ticket always starts as "new", whatever the client sends
            status=Status.NEW,
        )
        return Response(TicketSerializer(ticket).data, status=status.HTTP_201_CREATED)


class TicketDetailView(APIView):
    """GET / PUT / DELETE /api/tickets/<id>"""

    def get(self, request, ticket_id):
        return Response(TicketSerializer(get_own_ticket(request, ticket_id)).data)

    def put(self, request, ticket_id):
        ticket = get_own_ticket(request, ticket_id)
        # partial: the frontend sends only {"status": "closed"} to close a ticket
        serializer = TicketWriteSerializer(data=as_dict(request.data), partial=True)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            setattr(ticket, field, value)
        ticket.save()
        return Response(TicketSerializer(ticket).data)

    def delete(self, request, ticket_id):
        get_own_ticket(request, ticket_id).delete()
        return Response({"success": True})


class NoteListView(APIView):
    """GET / POST /api/tickets/<id>/notes"""

    def get(self, request, ticket_id):
        notes = Note.objects.filter(ticket=get_own_ticket(request, ticket_id))
        return Response(NoteSerializer(notes, many=True).data)

    def post(self, request, ticket_id):
        ticket = get_own_ticket(request, ticket_id)
        serializer = NoteSerializer(data=as_dict(request.data))
        serializer.is_valid(raise_exception=True)
        # Notes from the API are customer notes; staff notes are written in the admin
        note = serializer.save(ticket=ticket, user=request.user, is_staff=False)
        return Response(NoteSerializer(note).data, status=status.HTTP_201_CREATED)
