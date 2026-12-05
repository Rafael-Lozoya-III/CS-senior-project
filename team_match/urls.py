"""
URL configuration for team_match project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.contrib.auth import views
from django.urls import include, path
from accounts import views as account_views


urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("team-match/", include("matching.urls")),
    path("boards/", include("boards.urls")),
    path("notifications/", include("notifications.urls")),

    path(
        "projects/<str:project_id>/delete/",
        account_views.delete_project,
        name="delete_project",
    ),
    path(
        "students/<str:username>/friend-request/",
        account_views.send_friend_request,
        name="send_friend_request",
    ),
    path(
        "friend-requests/<str:request_id>/respond/",
        account_views.respond_friend_request,
        name="respond_friend_request",
    ),
    path(
        "students/<str:username>/remove-friend/",
        account_views.remove_friend,
        name="remove_friend",
    ),
    path(
        "students/<str:username>/cancel-friend-request/",
        account_views.cancel_friend_request,
        name="cancel_friend_request",
    ),
    path(
        "students/<str:username>/follow/",
        account_views.follow_student,
        name="follow_student",
    ),
    path(
        "students/<str:username>/unfollow/",
        account_views.unfollow_student,
        name="unfollow_student",
    ),
    path(
        "students/<str:username>/message/",
        account_views.start_conversation,
        name="start_conversation",
    ),
    path(
        "messages/",
        account_views.messages_dashboard,
        name="messages_dashboard",
    ),
    path(
        "messages/<str:conversation_id>/",
        account_views.private_conversation,
        name="private_conversation",
    ),
    path(
        "messages/<str:conversation_id>/respond/",
        account_views.respond_message_request,
        name="respond_message_request",
    ),
]
