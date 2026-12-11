from django.urls import path
from . import views

app_name = "orders"

urlpatterns = [
    path("waiter/", views.waiter_desk, name="waiter"),
    path("kitchen/", views.kitchen_kds, name="kitchen"),
]