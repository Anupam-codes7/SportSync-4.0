from django.db.models import Q
from rest_framework.generics import RetrieveAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Sport
from .serializers import SportSerializer


SORT_FIELDS = {"name": ("name", "slug"), "-name": ("-name", "slug")}


class CatalogueView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        published = Sport.objects.filter(is_published=True)
        categories = list(published.order_by("category").values_list("category", flat=True).distinct())
        query = request.query_params.get("q", "").strip()[:100]
        category = request.query_params.get("category", "").strip()[:80]
        sort = request.query_params.get("sort", "featured")
        sports = published
        if query:
            sports = sports.filter(
                Q(name__icontains=query) | Q(category__icontains=query) | Q(summary__icontains=query)
            )
        if category:
            sports = sports.filter(category=category)
        if sort in SORT_FIELDS:
            sports = sports.order_by(*SORT_FIELDS[sort])
        if request.query_params.get("featured") == "1":
            sports = sports[:4]
        return Response({"sports": SportSerializer(sports, many=True).data, "categories": categories})


class SportDetailView(RetrieveAPIView):
    permission_classes = [AllowAny]
    queryset = Sport.objects.filter(is_published=True)
    serializer_class = SportSerializer
    lookup_field = "slug"
