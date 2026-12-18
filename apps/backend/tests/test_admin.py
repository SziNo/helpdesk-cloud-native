"""Django admin for staff: login page, lists with filters / search, staff notes."""

import pytest
from django.db.models import RestrictedError
from django.test import Client

from accounts.models import User
from tickets.models import Note, Ticket

pytestmark = pytest.mark.django_db


@pytest.fixture
def customer():
    return User.objects.create_user("customer@example.com", "Customer", "Correct-Horse-42")


@pytest.fixture
def staff():
    return User.objects.create_superuser("staff@example.com", "Staff Member", "Correct-Horse-42")


@pytest.fixture
def ticket(customer):
    return Ticket.objects.create(user=customer, product="iMac", description="Screen flickers")


@pytest.fixture
def admin_client(staff):
    client = Client()
    client.force_login(staff)
    return client


def test_admin_login_page_loads():
    response = Client().get("/api/admin/login/")
    assert response.status_code == 200
    assert b"Support Desk admin" in response.content


def test_admin_redirects_anonymous_users_to_login():
    response = Client().get("/api/admin/")
    assert response.status_code == 302
    assert response["Location"].startswith("/api/admin/login/")


def test_customer_cannot_use_the_admin(customer):
    client = Client()
    client.force_login(customer)
    assert client.get("/api/admin/").status_code == 302


@pytest.mark.parametrize(
    "url",
    [
        "/api/admin/",
        "/api/admin/accounts/user/?is_staff__exact=1&q=staff",
        "/api/admin/tickets/ticket/?status__exact=new&product__exact=iMac&q=flicker",
        "/api/admin/tickets/note/?is_staff__exact=0&q=x",
        "/api/admin/accounts/user/add/",
    ],
)
def test_admin_pages_load_for_staff(admin_client, ticket, url):
    assert admin_client.get(url).status_code == 200


def test_ticket_list_filter_and_search(admin_client, ticket, customer):
    Ticket.objects.create(user=customer, product="iPad", description="Battery", status="closed")
    response = admin_client.get("/api/admin/tickets/ticket/?status__exact=new&q=flicker")
    assert response.context["cl"].result_count == 1


def test_a_note_added_in_the_admin_is_a_staff_note(admin_client, ticket, staff):
    response = admin_client.post(
        "/api/admin/tickets/note/add/", {"ticket": ticket.id, "text": "We are on it"}
    )
    assert response.status_code == 302, response.content
    note = Note.objects.get()
    assert note.is_staff is True
    assert note.user == staff


def test_staff_user_with_notes_cannot_be_deleted_but_a_customer_can(ticket, customer, staff):
    Note.objects.create(ticket=ticket, user=customer, text="Customer note")
    other_customer = User.objects.create_user("other@example.com", "Other", "Correct-Horse-42")
    other_ticket = Ticket.objects.create(user=other_customer, product="iPad", description="x")
    Note.objects.create(ticket=other_ticket, user=staff, text="Staff answer")

    # RESTRICT: the staff answer on someone else's ticket keeps the staff user
    with pytest.raises(RestrictedError):
        staff.delete()

    # The customer goes with their tickets and notes
    customer.delete()
    assert not Ticket.objects.filter(id=ticket.id).exists()
    assert Note.objects.filter(user=staff).count() == 1
