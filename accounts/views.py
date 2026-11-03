
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.utils import timezone

from boards.models import Class, Team

from .forms import (
    StudentProfileForm,
    StudentSignUpForm,
    ClassForm,
    ProjectForm,
    CalendarEventForm,
)
from .models import (
    StudentProfile,
    Project,
    ProjectApplication,
    CalendarEvent,
)


@login_required
def profile(request):
    if not StudentProfile.objects.filter(user=request.user).exists():
        raise PermissionDenied

    student_profile = StudentProfile.objects.get(user=request.user)

    return render(
        request,
        "accounts/profile.html",
        {"student_profile": student_profile},
    )


@login_required
def edit_profile(request):
    if not StudentProfile.objects.filter(user=request.user).exists():
        raise PermissionDenied

    student_profile = StudentProfile.objects.get(user=request.user)

    if request.method == "POST":
        form = StudentProfileForm(
            request.POST,
            instance=student_profile,
            user=request.user,
        )

        if form.is_valid():
            form.save()
            return redirect("profile")

    else:
        form = StudentProfileForm(
            instance=student_profile,
            user=request.user,
        )

    return render(
        request,
        "accounts/edit_profile.html",
        {"form": form},
    )


@login_required
def discover(request):
    projects = Project.objects.select_related(
        "creator",
        "class_group",
    ).order_by("-created_at")

    return render(
        request,
        "accounts/discover.html",
        {"projects": projects},
    )


@login_required
def my_teams(request):
    if not StudentProfile.objects.filter(user=request.user).exists():
        raise PermissionDenied

    created_projects = Project.objects.filter(
        creator=request.user
    ).select_related(
        "class_group"
    ).order_by("-created_at")

    joined_projects = Project.objects.filter(
        applications__applicant=request.user,
        applications__status="accepted",
    ).select_related(
        "creator",
        "class_group",
    ).distinct().order_by("-created_at")

    return render(
        request,
        "accounts/my_teams.html",
        {
            "created_projects": created_projects,
            "joined_projects": joined_projects,
        },
    )


@login_required
def project_detail(request, project_id):
    project = get_object_or_404(
        Project.objects.select_related("creator", "class_group"),
        id=project_id,
    )

    applications = []

    if project.creator_id == request.user.id:
        applications = project.applications.filter(
            status="pending"
        ).select_related("applicant")

    accepted_members = project.applications.filter(
        status="accepted"
    ).select_related("applicant")

    member_count = accepted_members.count() + 1

    user_application = None

    if project.creator_id != request.user.id:
        user_application = project.applications.filter(
            applicant=request.user
        ).first()

    return render(
        request,
        "accounts/project_detail.html",
        {
            "project": project,
            "applications": applications,
            "accepted_members": accepted_members,
            "member_count": member_count,
            "user_application": user_application,
        },
    )


def signup(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = StudentSignUpForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                user = form.save()

            login(request, user)
            return redirect("discover")
    else:
        form = StudentSignUpForm()

    return render(
        request,
        "accounts/signup.html",
        {"form": form},
    )


@login_required
def professor_classes(request):
    if not hasattr(request.user, "teacherprofile"):
        raise PermissionDenied

    classes = Class.objects.filter(
        teacher=request.user
    ).prefetch_related("members")

    return render(
        request,
        "accounts/professor_classes.html",
        {"classes": classes},
    )



@login_required
def home(request):
    if hasattr(request.user, "teacherprofile"):
        return redirect("professor_classes")

    if not StudentProfile.objects.filter(user=request.user).exists():
        raise PermissionDenied

    enrolled_classes = list(
        Class.objects.filter(
            members=request.user
        ).order_by("name")
    )

    created_projects = list(
        Project.objects.filter(
            creator=request.user
        ).order_by("-created_at")
    )

    joined_projects = list(
        Project.objects.filter(
            applications__applicant=request.user,
            applications__status="accepted",
        ).distinct().order_by("-created_at")
    )

    classroom_teams = list(
        Team.objects.filter(
            members=request.user
        ).order_by("name")
    )

    calendar_events = list(
    CalendarEvent.objects.filter(
        user=request.user
    ).order_by("date", "title")
    )

    today = timezone.localdate()

    upcoming_events = [
        event for event in calendar_events
        if event.date >= today and not event.is_completed
    ]

    completed_events = sorted(
        [
            event for event in calendar_events
            if event.is_completed
        ],
        key=lambda event: event.completed_at or timezone.now(),
        reverse=True,
    )

    calendar_events_data = [
    {
        "id": str(event.pk),
        "title": event.title,
        "date": event.date.isoformat(),
        "description": event.description,
        "toggle_url":  reverse(
            "toggle_calendar_event",
            args=[str(event.pk)],
        ),
        "edit_url": reverse(
            "edit_calendar_event",
            args=[str(event.pk)],
        ),
        "delete_url": reverse(
            "delete_calendar_event",
            args=[str(event.pk)],
        ),
        "is_completed": event.is_completed,
            }
            for event in calendar_events
            ]

    context = {
        "enrolled_classes": enrolled_classes,
        "created_projects": created_projects,
        "joined_projects": joined_projects,
        "classroom_teams": classroom_teams,
        "class_count": len(enrolled_classes),
        "project_count": len(created_projects) + len(joined_projects),
        "team_count": len(classroom_teams),
        "calendar_events": calendar_events,
        "completed_events": completed_events,
        "upcoming_events": upcoming_events[:5],
        "calendar_events_data": calendar_events_data,
    }

    return render(request, "accounts/home.html", context)



@login_required
def create_class(request):
    if not hasattr(request.user, "teacherprofile"):
        raise PermissionDenied

    if request.method == "POST":
        form = ClassForm(request.POST)

        if form.is_valid():
            new_class = form.save(commit=False)
            new_class.teacher = request.user
            new_class.save()

            return redirect("professor_classes")
    else:
        form = ClassForm()

    return render(
        request,
        "accounts/create_class.html",
        {"form": form},
    )


@login_required
def create_project(request):
    if not StudentProfile.objects.filter(user=request.user).exists():
        raise PermissionDenied

    if request.method == "POST":
        form = ProjectForm(request.POST, user=request.user)

        if form.is_valid():
            project = form.save(commit=False)
            project.creator = request.user
            project.save()

            return redirect("discover")
    else:
        form = ProjectForm(user=request.user)

    return render(
        request,
        "accounts/create_project.html",
        {"form": form},
    )


@login_required
@require_POST
def apply_to_project(request, project_id):
    if not StudentProfile.objects.filter(user=request.user).exists():
        raise PermissionDenied

    project = get_object_or_404(Project, id=project_id)

    if project.creator_id == request.user.id:
        messages.error(
            request,
            "You cannot apply to your own project."
        )
        return redirect("project_detail", project_id=project.id)

    existing_application = ProjectApplication.objects.filter(
        project=project,
        applicant=request.user,
    ).first()

    if existing_application:
        messages.info(
            request,
            "You have already applied to this project."
        )
        return redirect("project_detail", project_id=project.id)

    member_count = (
        project.applications.filter(status="accepted").count() + 1
    )

    if member_count >= project.max_members:
        messages.error(
            request,
            "This project is already full."
        )
        return redirect("project_detail", project_id=project.id)

    if project.class_group and not project.class_group.members.filter(
        id=request.user.id
    ).exists():
        messages.error(
            request,
            "You must belong to this class to apply."
        )
        return redirect("project_detail", project_id=project.id)

    try:
        with transaction.atomic():
            ProjectApplication.objects.create(
                project=project,
                applicant=request.user,
            )
    except IntegrityError:
        messages.info(
            request,
            "You have already applied to this project."
        )
        return redirect("project_detail", project_id=project.id)

    messages.success(
        request,
        "Application submitted successfully!"
    )

    return redirect("project_detail", project_id=project.id)


@login_required
@require_POST
def review_project_application(request, application_id):
    decision = request.POST.get("decision")

    if decision not in ("accept", "reject"):
        messages.error(request, "Invalid decision.")
        return redirect("discover")

    with transaction.atomic():
        application = get_object_or_404(
            ProjectApplication.objects.select_related("project"),
            id=application_id,
        )

        project = get_object_or_404(
            Project.objects.select_for_update(),
            id=application.project_id,
        )

        if project.creator_id != request.user.id:
            raise PermissionDenied

        if application.status != "pending":
            messages.error(
                request,
                "This application has already been reviewed."
            )
            return redirect("project_detail", project_id=project.id)

        if decision == "accept":
            member_count = (
                project.applications.filter(status="accepted").count() + 1
            )

            if member_count >= project.max_members:
                messages.error(
                    request,
                    "This project is already full."
                )
                return redirect("project_detail", project_id=project.id)

            application.status = "accepted"
            application.save(update_fields=["status"])

            messages.success(
                request,
                "Application accepted!"
            )

        elif decision == "reject":
            application.status = "rejected"
            application.save(update_fields=["status"])

            messages.success(
                request,
                "Application rejected."
            )

    return redirect("project_detail", project_id=project.id)


@login_required
@require_POST
def create_calendar_event(request):
    if not StudentProfile.objects.filter(user=request.user).exists():
        raise PermissionDenied

    form = CalendarEventForm(request.POST)

    if form.is_valid():
        event = form.save(commit=False)
        event.user = request.user
        event.save()

        messages.success(request, "Event added to your calendar!")
    else:
        messages.error(
            request,
            "Could not add event. Please check the title and date.",
        )

    return redirect("home")


@login_required
@require_POST
def toggle_calendar_event(request, event_id):
    if not StudentProfile.objects.filter(user=request.user).exists():
        raise PermissionDenied

    event = get_object_or_404(
        CalendarEvent,
        pk=event_id,
        user=request.user,
    )

    event.is_completed = not event.is_completed

    if event.is_completed:
        event.completed_at = timezone.now()
    else:
        event.completed_at = None

    event.save(update_fields=["is_completed", "completed_at"])

    return redirect("home")


@login_required
@require_POST
def edit_calendar_event(request, event_id):
    if not StudentProfile.objects.filter(user=request.user).exists():
        raise PermissionDenied

    event = get_object_or_404(
        CalendarEvent,
        pk=event_id,
        user=request.user,
    )

    form = CalendarEventForm(request.POST, instance=event)

    if form.is_valid():
        form.save()
        messages.success(request, "Event updated successfully!")
    else:
        messages.error(
            request,
            "Could not update event. Please check the information.",
        )

    return redirect("home")

@login_required
@require_POST
def delete_calendar_event(request, event_id):
    if not StudentProfile.objects.filter(user=request.user).exists():
        raise PermissionDenied

    event = get_object_or_404(
        CalendarEvent,
        pk=event_id,
        user=request.user,
    )

    event.delete()

    messages.success(request, "Event deleted successfully!")

    return redirect("home")
