from django.contrib import admin
from .models import Product, Plan, Subscription, Invoice, StripeCustomer


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'is_active', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('code', 'name')
    ordering = ('code',)
    readonly_fields = ('id', 'created_at', 'updated_at')


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ('product', 'code', 'name', 'price', 'currency', 'interval', 'is_active')
    list_filter = ('product', 'is_active', 'interval')
    search_fields = ('code', 'name', 'product__code')
    ordering = ('product__code', 'price')
    readonly_fields = ('id', 'created_at', 'updated_at')


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ('organization', 'product', 'plan', 'status', 'is_active', 'current_period_end')
    list_filter = ('status', 'is_active', 'product')
    search_fields = ('organization__name', 'product__code', 'stripe_subscription_id')
    ordering = ('-created_at',)
    readonly_fields = ('id', 'created_at', 'updated_at')


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ('stripe_invoice_id', 'organization', 'amount', 'currency', 'status', 'paid_at')
    list_filter = ('status', 'currency')
    search_fields = ('stripe_invoice_id', 'organization__name')
    ordering = ('-created_at',)
    readonly_fields = ('id', 'created_at', 'updated_at')


@admin.register(StripeCustomer)
class StripeCustomerAdmin(admin.ModelAdmin):
    list_display = ('user', 'stripe_customer_id', 'created_at')
    search_fields = ('user__email', 'stripe_customer_id')
    ordering = ('-created_at',)
    readonly_fields = ('id', 'created_at', 'updated_at')
