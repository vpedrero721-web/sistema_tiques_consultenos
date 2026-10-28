from django.urls import path
from django.contrib.auth import views as auth_views

from . import views


urlpatterns = [
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="mesa_ayuda/login.html"
        ),
        name="login",
    ),
    path(
        "logout/",
        auth_views.LogoutView.as_view(),
        name="logout",
    ),
    path("", views.inicio, name="inicio"),
    path(
        "tiques/nuevo/",
        views.crear_tique,
        name="crear_tique",
    ),
    path(
        "tiques/<int:pk>/derivar/",
        views.derivar_tique,
        name="derivar_tique",
    ),
    path(
        "tiques/<int:pk>/cerrar/",
        views.cerrar_tique,
        name="cerrar_tique",
    ),
    path(
        "tiques/<int:pk>/",
        views.previsualizar_tique,
        name="previsualizar_tique",
    ),
]
