from rest_framework import serializers

from .models import Sport


class SportSerializer(serializers.ModelSerializer):
    imageAlt = serializers.CharField(source="image_alt")
    featuredOrder = serializers.IntegerField(source="featured_order")

    class Meta:
        model = Sport
        fields = [
            "slug", "name", "category", "setting", "format", "image", "imageAlt",
            "line", "summary", "description", "equipment", "featuredOrder",
        ]
