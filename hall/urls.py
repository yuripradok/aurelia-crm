from django.urls import path
from . import views

app_name = "hall"

urlpatterns = [
    path("", views.hall_overview, name="overview"),
]