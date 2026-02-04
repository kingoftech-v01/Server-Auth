"""
Serializers for the Billing app.

Based on specifications from 04-endpoints-api.md.
"""

from rest_framework import serializers
from .models import Product, Plan, Subscription, Invoice


class ProductSerializer(serializers.ModelSerializer):
    """Serializer for Product model."""

    class Meta:
        model = Product
        fields = ['id', 'code', 'name', 'description', 'logo_url', 'is_active']
        read_only_fields = ['id']


class PlanSerializer(serializers.ModelSerializer):
    """Serializer for Plan model."""

    product = ProductSerializer(read_only=True)

    class Meta:
        model = Plan
        fields = [
            'id', 'product', 'code', 'name', 'description',
            'price', 'currency', 'interval', 'features', 'is_active'
        ]
        read_only_fields = ['id']


class PlanListSerializer(serializers.ModelSerializer):
    """Simplified serializer for listing plans."""

    product = serializers.SerializerMethodField()

    class Meta:
        model = Plan
        fields = [
            'id', 'product', 'code', 'name', 'description',
            'price', 'currency', 'interval', 'features', 'is_active'
        ]

    def get_product(self, obj):
        return {
            'code': obj.product.code,
            'name': obj.product.name
        }


class SubscribeSerializer(serializers.Serializer):
    """Serializer for subscription creation."""

    plan_id = serializers.UUIDField(required=True)


class SubscriptionSerializer(serializers.ModelSerializer):
    """Serializer for Subscription model."""

    product = serializers.SerializerMethodField()
    plan = serializers.SerializerMethodField()

    class Meta:
        model = Subscription
        fields = [
            'id', 'product', 'plan', 'status', 'is_active',
            'current_period_start', 'current_period_end',
            'auto_renew', 'started_at', 'cancelled_at'
        ]

    def get_product(self, obj):
        return {
            'code': obj.product.code,
            'name': obj.product.name
        }

    def get_plan(self, obj):
        return {
            'code': obj.plan.code,
            'name': obj.plan.name,
            'price': str(obj.plan.price)
        }


class InvoiceSerializer(serializers.ModelSerializer):
    """Serializer for Invoice model."""

    class Meta:
        model = Invoice
        fields = [
            'id', 'stripe_invoice_id', 'amount', 'currency',
            'status', 'period_start', 'period_end', 'paid_at',
            'stripe_pdf_url', 'created_at'
        ]
        read_only_fields = ['id', 'created_at']
