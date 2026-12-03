from django.urls import path

from . import views


urlpatterns = [
    path("", views.team_match_chat, name="team_match_chat"),
]
