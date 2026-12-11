from django.urls import path
from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.home_dashboard, name="home"),
    path("role-login/", views.role_login, name="role_login"),
    path("role-logout/", views.role_logout, name="role_logout"),
    path("team/", views.team_operations, name="team"),
]