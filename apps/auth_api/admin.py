from django.contrib import admin
from .models import RefreshToken, AuditLog


@admin.register(RefreshToken)
class RefreshTokenAdmin(admin.ModelAdmin):
    list_display = ('user', 'is_revoked', 'expires_at', 'created_at', 'last_used')
    list_filter = ('is_revoked', 'created_at')
    search_fields = ('user__email',)
    ordering = ('-created_at',)
    readonly_fields = ('id', 'token_hash', 'created_at')

    def has_add_permission(self, request):
        return False  # Tokens should only be created programmatically


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('action', 'user', 'status', 'ip_address', 'created_at')
    list_filter = ('action', 'status', 'created_at')
    search_fields = ('user__email', 'ip_address')
    ordering = ('-created_at',)
    readonly_fields = ('id', 'user', 'action', 'ip_address', 'user_agent', 'status', 'error_message', 'data', 'created_at')

    def has_add_permission(self, request):
        return False  # Audit logs should only be created programmatically

    def has_change_permission(self, request, obj=None):
        return False  # Audit logs are immutable

    def has_delete_permission(self, request, obj=None):
        return False  # Audit logs cannot be deleted
