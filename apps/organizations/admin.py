from django.contrib import admin
from .models import Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    """Admin configuration for Organization model."""

    list_display = ('name', 'slug', 'owner', 'is_active', 'created_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('name', 'slug', 'owner__email')
    ordering = ('-created_at',)
    readonly_fields = ('id', 'slug', 'created_at', 'updated_at')

    fieldsets = (
        (None, {'fields': ('id', 'owner', 'name', 'slug')}),
        ('Details', {'fields': ('description', 'logo_url')}),
        ('Status', {'fields': ('is_active',)}),
        ('Timestamps', {'fields': ('created_at', 'updated_at')}),
    )
