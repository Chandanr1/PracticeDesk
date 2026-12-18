from django.contrib.auth.views import LogoutView
from django.urls import include, path
from django.views.generic import RedirectView

from desk import views

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="workspace")),
    path("healthz/", views.health, name="health"),
    path("signup/", views.signup, name="signup"),
    path("login/", views.SignIn.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("workspace/", views.workspace, name="workspace"),
    path("checks/", views.queue_check, name="queue_check"),
    path("firms/<uuid:firm_id>/", views.workspace, name="practice"),
    path("firms/<uuid:firm_id>/checks/", views.queue_check, name="practice_check"),
    path("firms/<uuid:firm_id>/clients/", views.manage_clients, name="manage_clients"),
    path("firms/<uuid:firm_id>/clients/<uuid:client_id>/", views.client_workspace, name="client"),
    path("firms/<uuid:firm_id>/clients/<uuid:client_id>/", include("desk.documents")),
    path("firms/<uuid:firm_id>/clients/<uuid:client_id>/", include("desk.chat")),
    path("firms/<uuid:firm_id>/clients/<uuid:client_id>/access/", views.manage_access, name="manage_access"),
]
