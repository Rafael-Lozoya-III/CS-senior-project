
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from . import views


urlpatterns = [
    path(
        "",
        views.home,
        name="home",
    ),

    path(
        "calendar/events/create/",
        views.create_calendar_event,
        name="create_calendar_event",
    ),

    path(
        "calendar/events/<str:event_id>/delete/",
        views.delete_calendar_event,
        name="delete_calendar_event",
    ),

    path(
        "calendar/events/<str:event_id>/toggle/",
        views.toggle_calendar_event,
        name="toggle_calendar_event",
    ),

    path(
        "calendar/events/<str:event_id>/edit/",
        views.edit_calendar_event,
        name="edit_calendar_event",
    ),

    path(
        "accounts/login/",
        LoginView.as_view(
            template_name="accounts/login.html",
            redirect_authenticated_user=True,
        ),
        name="login",
    ),

    path(
        "accounts/logout/",
        LogoutView.as_view(next_page="login"),
        name="logout",
    ),

    path(
        "accounts/signup/",
        views.signup,
        name="signup",
    ),

    path(
        "profile/",
        views.profile,
        name="profile",
    ),

    path(
        "profile/edit/",
        views.edit_profile,
        name="edit_profile",
    ),

    path(
        "profile/suggest/",
        views.suggest_profile,
        name="suggest_profile",
    ),

    path(
        "students/<str:username>/",
        views.student_public_profile,
        name="student_public_profile",
    ),

    path(
        "professor/classes/",
        views.professor_classes,
        name="professor_classes",
    ),

    path(
        "professor/classes/create/",
        views.create_class,
        name="create_class",
    ),

    path(
        "professor/classes/<str:class_id>/roster/",
        views.manage_class_roster,
        name="manage_class_roster",
    ),

    path(
        "discover/",
        views.discover,
        name="discover",
    ),

    path(
        "my-teams/",
        views.my_teams,
        name="my_teams",
    ),

    path(
        "projects/create/",
        views.create_project,
        name="create_project",
    ),

    path(
        "projects/<str:project_id>/edit/",
        views.edit_project,
        name="edit_project",
    ),

    path(
        "projects/applications/<str:application_id>/review/",
        views.review_project_application,
        name="review_project_application",
    ),

    path(
        "projects/<str:project_id>/apply/",
        views.apply_to_project,
        name="apply_to_project",
    ),

    path(
        "projects/<str:project_id>/workspace/",
        views.project_workspace,
        name="project_workspace",
    ),
        path(
        "projects/<str:project_id>/progress/create/",
        views.create_progress_update,
        name="create_progress_update",
    ),

    path(
        "projects/<str:project_id>/progress/<str:update_id>/edit/",
        views.edit_progress_update,
        name="edit_progress_update",
    ),

    path(
        "projects/<str:project_id>/progress/<str:update_id>/delete/",
        views.delete_progress_update,
        name="delete_progress_update",
    ),

    path(
        "projects/<str:project_id>/chat/",
        views.project_chat,
        name="project_chat",
    ),

    path(
        "projects/<str:project_id>/",
        views.project_detail,
        name="project_detail",
    ),

    path(
        "projects/<str:project_id>/members/<str:username>/remove/",
        views.remove_project_member,
        name="remove_project_member",
    ),

    path(
        "projects/<str:project_id>/leave/",
        views.leave_project,
        name="leave_project",
    ),
]
