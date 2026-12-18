from django.contrib import admin

from tickets.models import Note, Ticket


def _mark_staff_note(note, request):
    """A note written in the admin is a staff answer from the logged-in staff user."""
    if note._state.adding:
        note.user = request.user
        note.is_staff = True


class NoteInline(admin.TabularInline):
    model = Note
    extra = 1
    fields = ("text", "user", "is_staff", "created_at")
    readonly_fields = ("user", "is_staff", "created_at")
    # Notes are a conversation: they are answered, not edited away
    can_delete = False


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("id", "product", "status", "user", "created_at", "updated_at")
    list_filter = ("status", "product")
    search_fields = ("id", "description", "user__email", "user__name")
    list_select_related = ("user",)
    readonly_fields = ("id", "user", "created_at", "updated_at")
    fields = ("id", "user", "product", "status", "description", "created_at", "updated_at")
    date_hierarchy = "created_at"
    inlines = [NoteInline]

    def has_add_permission(self, request):
        # Customers open tickets in the app; staff work on existing ones
        return False

    def save_formset(self, request, form, formset, change):
        notes = formset.save(commit=False)
        for note in notes:
            _mark_staff_note(note, request)
            note.save()
        formset.save_m2m()


@admin.register(Note)
class NoteAdmin(admin.ModelAdmin):
    list_display = ("id", "ticket", "user", "is_staff", "created_at")
    list_filter = ("is_staff",)
    search_fields = ("text", "ticket__id", "user__email")
    list_select_related = ("ticket", "user")
    raw_id_fields = ("ticket",)
    readonly_fields = ("id", "user", "is_staff", "created_at", "updated_at")
    fields = ("id", "ticket", "text", "user", "is_staff", "created_at", "updated_at")

    def save_model(self, request, obj, form, change):
        _mark_staff_note(obj, request)
        super().save_model(request, obj, form, change)
