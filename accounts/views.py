
import csv
import io

from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.contrib import messages
from django.contrib.auth import login, get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import Http404, JsonResponse
from litellm import project
from matching.services import rank_candidates
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.utils import timezone
from notifications.models import Notification
from django.db.models import Q
from .models import FriendRequest
from datetime import timedelta
from .models import Follow
from .models import PrivateConversation, PrivateMessage
import re

from boards.models import Class, ClassRosterEntry, Team

from .forms import (
    StudentProfileForm,
    StudentSignUpForm,
    ClassForm,
    ProjectForm,
    CalendarEventForm,
    ProjectProgressUpdateForm,
)

from .models import (
    StudentProfile,
    Project,
    ProjectApplication,
    ProjectChatMessage,
    CalendarEvent,
    ProjectProgressUpdate,
)

def get_professor_dashboard_context(user):
    classes = list(
        Class.objects.filter(
            teacher=user
        ).order_by("name")
    )

    classroom_stats = []
    all_student_ids = set()
    all_team_student_ids = set()

    total_projects = 0
    total_teams = 0
    total_enrollments = 0
    total_team_enrollments = 0

    for classroom in classes:
        student_ids = set(
            classroom.members.values_list("pk", flat=True)
        )

        teams = list(
            Team.objects.filter(class_group=classroom)
        )

        project_count = Project.objects.filter(
            class_group=classroom
        ).count()

        team_student_ids = set()

        for team in teams:
            team_student_ids.update(
                team.members.values_list("pk", flat=True)
            )

        # Only count students currently enrolled.
        team_student_ids &= student_ids

        student_count = len(student_ids)
        assigned_count = len(team_student_ids)

        participation = (
            round(assigned_count / student_count * 100)
            if student_count else 0
        )

        classroom_stats.append({
            "classroom": classroom,
            "student_count": student_count,
            "project_count": project_count,
            "team_count": len(teams),
            "assigned_count": assigned_count,
            "unassigned_count": student_count - assigned_count,
            "participation": participation,
        })

        all_student_ids.update(student_ids)
        all_team_student_ids.update(team_student_ids)

        total_projects += project_count
        total_teams += len(teams)
        total_enrollments += student_count
        total_team_enrollments += assigned_count

    return {
        "classes": classes,
        "classroom_stats": classroom_stats,
        "class_count": len(classes),
        "student_count": len(all_student_ids),
        "project_count": total_projects,
        "team_count": total_teams,
        "assigned_student_count": len(all_team_student_ids),
        "unassigned_student_count": len(
            all_student_ids - all_team_student_ids
        ),
        "overall_participation": (
            round(
                total_team_enrollments / total_enrollments * 100
            )
            if total_enrollments else 0
        ),
    }

@login_required
def profile(request):
    if hasattr(request.user, "teacherprofile"):
        context = get_professor_dashboard_context(
            request.user
        )

        return render(
            request,
            "accounts/professor_profile.html",
            context,
        )

    if not StudentProfile.objects.filter(
        user=request.user
    ).exists():
        raise PermissionDenied

    student_profile = StudentProfile.objects.get(
        user=request.user
    )

    return render(
        request,
        "accounts/profile.html",
        {"student_profile": student_profile},
    )


@login_required
def student_public_profile(request, username):
    student_profile = get_object_or_404(
        StudentProfile,
        user__username=username,
    )

    skill_levels = student_profile.studentskill_set.all()

    projects = Project.objects.filter(
        creator=student_profile.user,
        class_group__isnull=True,
    ).order_by("-created_at")

    # Determine where the user opened the profile.
    back_source = request.GET.get("from", "discover")
    back_class = None
    back_project_url = None
    back_project_label = None

    if back_source == "classroom":
        class_slug = request.GET.get("class_slug")

        if class_slug:
            classroom = Class.objects.filter(
                slug=class_slug
            ).first()

            if classroom:
                viewer_allowed = (
                    classroom.teacher_id == request.user.id
                    or classroom.members.filter(
                        pk=request.user.pk
                    ).exists()
                )

                student_enrolled = classroom.members.filter(
                    pk=student_profile.user_id
                ).exists()

                if viewer_allowed and student_enrolled:
                    back_class = classroom

    elif back_source in ("project", "workspace"):
        project_id = request.GET.get("project_id", "")

        if (
            len(project_id) == 24
            and all(c in "0123456789abcdefABCDEF" for c in project_id)
        ):
            source_project = Project.objects.filter(
                pk=project_id
            ).first()

            if source_project:
                is_owner = (
                    source_project.creator_id == request.user.id
                )

                is_member = ProjectApplication.objects.filter(
                    project=source_project,
                    applicant=request.user,
                    status="accepted",
                ).exists()

                can_view = True
                can_open_workspace = is_owner or is_member

                if source_project.class_group_id:
                    enrolled = (
                        source_project.class_group.members.filter(
                            pk=request.user.pk
                        ).exists()
                    )

                    can_view = is_owner or enrolled

                    can_open_workspace = (
                        enrolled
                        and source_project.team_id is not None
                        and source_project.team.members.filter(
                            pk=request.user.pk
                        ).exists()
                    )

                if back_source == "project" and can_view:
                    project_from = request.GET.get(
                        "project_from", "discover"
                    )

                    if project_from not in (
                        "home",
                        "discover",
                        "my_teams",
                        "classroom",
                        "workspace",
                    ):
                        project_from = "discover"

                    back_project_url = reverse(
                        "project_detail",
                        args=[source_project.pk],
                    ) + "?from=" + project_from

                    back_project_label = "Back to Project"

                elif (
                    back_source == "workspace"
                    and can_open_workspace
                ):
                    back_project_url = reverse(
                        "project_workspace",
                        args=[source_project.pk],
                    )

                    back_project_label = "Back to Workspace"
    friend_request = None
    friend_status = "none"

    if request.user != student_profile.user:
        friend_request = FriendRequest.objects.filter(
            Q(
                sender=request.user,
                recipient=student_profile.user,
            )
            | Q(
                sender=student_profile.user,
                recipient=request.user,
            )
        ).first()

        if friend_request:
            if friend_request.status == "accepted":
                friend_status = "friends"

            elif friend_request.status == "pending":
                if friend_request.sender_id == request.user.id:
                    friend_status = "sent"
                else:
                    friend_status = "received"

            elif friend_request.status == "rejected":
                cooldown = friend_request.updated_at + timedelta(seconds=25)

                if timezone.now() >= cooldown:
                    friend_status = "none"
                else:
                    friend_status = "rejected"


    followers = Follow.objects.filter(
        following=student_profile.user,
    ).order_by("-created_at")

    following = Follow.objects.filter(
        follower=student_profile.user,
    ).order_by("-created_at")

    friendships = FriendRequest.objects.filter(
        Q(sender=student_profile.user)
        | Q(recipient=student_profile.user),
        status="accepted",
    ).order_by("-updated_at")

    follower_count = followers.count()
    following_count = following.count()
    friend_count = friendships.count()

    is_following = Follow.objects.filter(
        follower=request.user,
        following=student_profile.user,
    ).exists()

    follows_you = Follow.objects.filter(
        follower=student_profile.user,
        following=request.user,
    ).exists()

    friend_users = []

    for friendship in friendships:
        if friendship.sender_id == student_profile.user_id:
            friend_users.append(friendship.recipient)
        else:
            friend_users.append(friendship.sender)


    return render(
        request,
        "accounts/student_public_profile.html",
        {
            "student_profile": student_profile,
            "skill_levels": skill_levels,
            "projects": projects,
            "back_class": back_class,
            "back_project_url": back_project_url,
            "back_project_label": back_project_label,
            "friend_request": friend_request,
            "friend_status": friend_status,
            "follower_count": follower_count,
            "following_count": following_count,
            "is_following": is_following,
            "followers": followers,
            "following": following,
            "friend_count": friend_count,
            "friend_users": friend_users,
            "follows_you": follows_you,
        },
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
@require_POST
def suggest_profile(request):
    if not StudentProfile.objects.filter(user=request.user).exists():
        raise PermissionDenied

    resume = request.FILES.get("resume")
    if not resume:
        return JsonResponse({"error": "Choose a resume first."}, status=400)

    import json

    from agents import Runner as AgentRunner

    from .ai_profile import build_profile_assistant, resume_context
    from .models import Interest, Skill, StudentSkill

    try:
        with resume_context(resume) as resume_text:
            assistant = build_profile_assistant(resume_text)

        result = AgentRunner.run_sync(
            assistant,
            "Read my resume and return profile suggestions in the required JSON format.",
        )
        suggestions = json.loads(result.final_output)
        if not isinstance(suggestions, dict):
            raise ValueError("The assistant returned an invalid response.")

        valid_levels = {level for level, _label in StudentSkill.LEVELS}
        valid_skill_ids = {str(skill.id) for skill in Skill.objects.all()}
        valid_interest_ids = {str(interest.id) for interest in Interest.objects.all()}

        skills = []
        for item in suggestions.get("skills", []):
            if not isinstance(item, dict):
                continue
            skill_id = str(item.get("id", ""))
            level = item.get("level")
            if skill_id in valid_skill_ids and type(level) is int and level in valid_levels:
                skills.append({"id": skill_id, "level": level})

        interests = [
            str(interest_id)
            for interest_id in suggestions.get("interests", [])
            if str(interest_id) in valid_interest_ids
        ]
        return JsonResponse({"skills": skills, "interests": interests})
    except (ValueError, json.JSONDecodeError) as error:
        return JsonResponse({"error": str(error)}, status=400)
    except Exception:
        import traceback
        traceback.print_exc()

        return JsonResponse(
            {"error": "Unable to generate suggestions right now."},
            status=502,
        )



@login_required
def discover(request):
    projects = list(
        Project.objects.filter(
            class_group__isnull=True
        ).select_related(
            "creator",
            "class_group",
        ).order_by("-created_at")
    )


    sort_by_match = request.GET.get("sort") == "match"

    student_profile = StudentProfile.objects.filter(
        user=request.user
    ).first()

    if student_profile:
        for project in projects:
            requirements = project.skill_requirements.select_related(
                "skill"
            )

            accepted_member_ids = list(
                project.applications.filter(
                    status="accepted"
                ).values_list("applicant_id", flat=True)
            )

            team_members = StudentProfile.objects.filter(
                user_id__in=[
                    project.creator_id,
                    *accepted_member_ids,
                ]
            )

            results = rank_candidates(
                [student_profile],
                requirements,
                team_members=team_members,
            )

            project.match_result = results[0] if results else None

    if sort_by_match and student_profile:
        projects.sort(
            key=lambda project: (
                project.match_result is None
                or not project.match_result.eligible,
                -project.match_result.score
                if project.match_result else 0,
            )
        )

    students = StudentProfile.objects.all().order_by(
        "user__username"
    )

    return render(
        request,
        "accounts/discover.html",
        {
            "projects": projects,
            "students": students,
            "sort_by_match": (
                sort_by_match and student_profile is not None
            ),
            "matching_available": student_profile is not None,
        },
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

    created_projects = [
    project
    for project in created_projects
    if can_access_project_progress(request.user, project)
]

    joined_projects = [
        project
        for project in joined_projects
        if can_access_project_progress(request.user, project)
    ]

    return render(
        request,
        "accounts/my_teams.html",
        {
            "created_projects": created_projects,
            "joined_projects": joined_projects,
        },
    )

def get_project_member_ids(project):
    """Return the IDs of current project team members."""

    if project.class_group_id is not None:
        if project.team_id is None:
            return set()

        if project.team.class_group_id != project.class_group_id:
            return set()

        enrolled_ids = set(
            project.class_group.members.values_list(
                "pk", flat=True
            )
        )

        team_member_ids = set(
            project.team.members.values_list(
                "pk", flat=True
            )
        )

        return enrolled_ids & team_member_ids

    member_ids = set(
        project.applications.filter(
            status="accepted"
        ).values_list("applicant_id", flat=True)
    )

    member_ids.add(project.creator_id)

    return member_ids


def get_project_member_count(project):
    """Return the current number of project members."""

    return len(get_project_member_ids(project))

def can_access_project_progress(user, project):
    """Check whether a user belongs to the project team."""

    if not user.is_authenticated:
        return False

    # Classroom projects
    if project.class_group_id is not None:

        if project.team_id is None:
            return False

        if project.team.class_group_id != project.class_group_id:
            return False

        return (
            project.class_group.members.filter(
                pk=user.pk
            ).exists()
            and project.team.members.filter(
                pk=user.pk
            ).exists()
        )

    # Independent project creator
    if project.creator_id == user.id:
        return True

    # Accepted independent team members
    return ProjectApplication.objects.filter(
        project=project,
        applicant=user,
        status="accepted",
    ).exists()


def can_manage_progress_update(user, update):
    """Only the author or project creator can modify an update."""

    if not can_access_project_progress(user, update.project):
        return False

    return (
        update.author_id == user.id
        or update.project.creator_id == user.id
    )

def get_project_progress_context(user, project):
    """Return progress updates and statistics for an authorized team member."""

    if project is None or not can_access_project_progress(user, project):
        return {
            "can_access_progress": False,
            "progress_updates": [],
            "progress_stats": {
                "total": 0,
                "planned": 0,
                "in_progress": 0,
                "completed": 0,
                "blocked": 0,
            },
        }

    progress_updates = list(
        ProjectProgressUpdate.objects.filter(
            project=project,
        ).select_related("author").order_by("-created_at")
    )

    progress_stats = {
        "total": len(progress_updates),

        "planned": sum(
            update.status == "planned"
            for update in progress_updates
        ),

        "in_progress": sum(
            update.status == "in_progress"
            for update in progress_updates
        ),

        "completed": sum(
            update.status == "completed"
            for update in progress_updates
        ),

        "blocked": sum(
            update.status == "blocked"
            for update in progress_updates
        ),
    }

    return {
        "can_access_progress": True,
        "progress_updates": progress_updates,
        "progress_stats": progress_stats,
    }

@login_required
def project_workspace(request, project_id):

    project = get_object_or_404(
        Project,
        id=project_id,
    )

    is_owner = project.creator_id == request.user.id

    # Require current project membership.
    if not can_access_project_progress(request.user, project):
        raise PermissionDenied

    # Classroom projects use their existing workspace.
    if project.class_group_id is not None:
        return redirect(
            project.team.get_absolute_url() + "?from=my_teams"
        )

    accepted_applications = ProjectApplication.objects.filter(
        project=project,
        status="accepted",
    ).select_related("applicant")

    team_members = [project.creator]

    for application in accepted_applications:
        if application.applicant_id != project.creator_id:
            team_members.append(application.applicant)

    pending_applications = []

    if is_owner:
        pending_applications = list(
            ProjectApplication.objects.filter(
                project=project,
                status="pending",
            ).select_related("applicant")
        )


    return render(
        request,
        "accounts/project_workspace.html",
        {
            "project": project,
            "is_owner": is_owner,
            "team_members": team_members,
            "member_count": len(team_members),
            "pending_applications": pending_applications,
            **get_project_progress_context(
                request.user,
                project,
            ),
        },
    )



@login_required
def project_detail(request, project_id):
    project = get_object_or_404(
        Project.objects.select_related("creator", "class_group"),
        id=project_id,
    )

    if (
        project.class_group_id
        and not project.class_group.members.filter(
            pk=request.user.pk
        ).exists()
    ):
        raise Http404

    skill_requirements = list(
        project.skill_requirements.select_related("skill")
    )
    core_skills = [
        requirement
        for requirement in skill_requirements
        if requirement.is_core
    ]
    supporting_skills = [
        requirement
        for requirement in skill_requirements
        if not requirement.is_core
    ]

    applications = []

    if project.creator_id == request.user.id:
        applications = project.applications.filter(
            status="pending"
        ).select_related("applicant")

    current_member_ids = get_project_member_ids(project)

    current_team_members = list(
        get_user_model().objects.filter(
            pk__in=list(current_member_ids)
        ).order_by("username")
    )

    current_team_members.sort(
        key=lambda member: member.pk != project.creator_id
    )

    can_view_candidates = can_access_project_progress(
        request.user,
        project,
    )
    can_edit_project = project.creator_id == request.user.id

    if project.class_group_id:
        can_edit_project = (
            can_edit_project
            and project.class_group.members.filter(
                pk=request.user.pk
            ).exists()
        )

    candidate_matches = []
    sort_candidates_by_match = request.GET.get("candidate_sort") == "match"

    if can_view_candidates:
        excluded_candidate_ids = set(current_member_ids)
        excluded_candidate_ids.add(project.creator_id)

        # Only the project owner can see pending applications.
        if project.creator_id == request.user.id:
            excluded_candidate_ids.update(
                project.applications.filter(
                    status="pending"
                ).values_list("applicant_id", flat=True)
            )

        candidate_profiles = StudentProfile.objects.exclude(
            user_id__in=list(excluded_candidate_ids)
        )

        if project.class_group_id:
            candidate_profiles = candidate_profiles.filter(
                user__enrolled_classes=project.class_group,
            )

        candidates = list(candidate_profiles.select_related("user"))
        team_members = list(
            StudentProfile.objects.filter(
                user_id__in=list(current_member_ids)
            )
        )
        candidate_matches = rank_candidates(
            candidates,
            skill_requirements,
            team_members=team_members,
        )

        if not sort_candidates_by_match:
            candidate_matches.sort(
                key=lambda result: (
                    result.student.user.first_name.lower(),
                    result.student.user.last_name.lower(),
                    result.student.user.username.lower(),
                )
            )

    member_count = len(current_member_ids)
    available_spots = max(
        project.max_members - member_count,
        0,
    )

    is_owner = project.creator_id == request.user.id

    is_project_full = available_spots == 0

    user_application = None

    if project.creator_id != request.user.id:
        user_application = project.applications.filter(
            applicant=request.user
        ).first()

    can_access_chat = can_access_project_progress(
        request.user,
        project,
    )

    back_source = request.GET.get("from", "discover")

    if back_source not in (
        "home",
        "discover",
        "my_teams",
        "classroom",
        "workspace",
    ):
        back_source = "discover"

    if back_source == "classroom" and not project.class_group_id:
        back_source = "discover"

    return render(
        request,
        "accounts/project_detail.html",
        {
            "project": project,
            "core_skills": core_skills,
            "supporting_skills": supporting_skills,
            "skill_count": len(core_skills) + len(supporting_skills),
            "applications": applications,
            "current_team_members": current_team_members,
            "member_count": member_count,
            "user_application": user_application,
            "back_source": back_source,
            "can_access_chat": can_access_chat,
            "candidate_matches": candidate_matches,
            "can_view_candidates": can_view_candidates,
            "can_edit_project": can_edit_project,
            "sort_candidates_by_match": sort_candidates_by_match,
            "available_spots": available_spots,
            "is_owner": is_owner,
            "is_project_full": is_project_full,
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

    context = get_professor_dashboard_context(
        request.user
    )

    return render(
        request,
        "accounts/professor_classes.html",
        context,
    )


@login_required
def manage_class_roster(request, class_id):
    """Allow a professor to manage their approved class roster."""

    if not hasattr(request.user, "teacherprofile"):
        raise PermissionDenied

    class_group = get_object_or_404(
        Class,
        pk=class_id,
        teacher=request.user,
    )


    if request.method == "POST":

        if request.POST.get("action") == "remove_student":
            entry_id = request.POST.get("entry_id")

            entry = get_object_or_404(
                ClassRosterEntry,
                pk=entry_id,
                class_group=class_group,
            )

            removed_email = entry.email

            # Find enrolled accounts using this email.
            enrolled_students = list(
                class_group.members.filter(
                    email__iexact=removed_email
                )
            )

            with transaction.atomic():
                for student in enrolled_students:

                    # Remove the student from all classroom teams.
                    classroom_teams = Team.objects.filter(
                        class_group=class_group,
                        members=student,
                    )

                    for team in list(classroom_teams):
                        team.members.remove(student)

                    # Invalidate active project applications.
                    ProjectApplication.objects.filter(
                        project__class_group=class_group,
                        applicant=student,
                        status__in=["pending", "accepted"],
                    ).update(status="rejected")

                    # Remove classroom membership.
                    class_group.members.remove(student)

                # Remove the email from the approved roster.
                entry.delete()

            messages.success(
                request,
                f"{removed_email} was removed from the approved roster."
            )

            return redirect(
                "manage_class_roster",
                class_id=class_id,
            )


        if request.POST.get("action") == "add_student":
            email = request.POST.get("student_email", "").strip().lower()

            try:
                validate_email(email)

                if not email.endswith("@utrgv.edu"):
                    raise ValidationError("Not a UTRGV email.")

            except ValidationError:
                messages.error(
                    request,
                    "Please enter a valid UTRGV student email."
                )
                return redirect("manage_class_roster", class_id=class_id)

            _, created = ClassRosterEntry.objects.get_or_create(
                class_group=class_group,
                email=email,
            )

            if created:
                messages.success(
                    request,
                    f"{email} was added to the approved roster."
                )
            else:
                messages.info(
                    request,
                    f"{email} is already on the approved roster."
                )

            return redirect("manage_class_roster", class_id=class_id)

        uploaded_file = request.FILES.get("roster_file")


        if not uploaded_file:
            messages.error(request, "Please select a CSV file.")
            return redirect("manage_class_roster", class_id=class_id)

        if not uploaded_file.name.lower().endswith(".csv"):
            messages.error(request, "Please upload a CSV file.")
            return redirect("manage_class_roster", class_id=class_id)

        if uploaded_file.size > 1024 * 1024:
            messages.error(request, "CSV files must be smaller than 1 MB.")
            return redirect("manage_class_roster", class_id=class_id)

        try:
            csv_text = uploaded_file.read().decode("utf-8-sig")
            reader = csv.DictReader(io.StringIO(csv_text))

            if not reader.fieldnames or "email" not in [
                field.strip().lower() for field in reader.fieldnames
            ]:
                messages.error(
                    request,
                    "CSV must contain an email column."
                )
                return redirect("manage_class_roster", class_id=class_id)

            email_column = next(
                field for field in reader.fieldnames
                if field.strip().lower() == "email"
            )

            valid_emails = set()
            invalid_count = 0

            for row in reader:
                email = (row.get(email_column) or "").strip().lower()

                try:
                    validate_email(email)
                    if not email.endswith("@utrgv.edu"):
                        raise ValidationError("Not a UTRGV email.")

                    valid_emails.add(email)

                except ValidationError:
                    invalid_count += 1

            added_count = 0

            for email in valid_emails:
                _, created = ClassRosterEntry.objects.get_or_create(
                    class_group=class_group,
                    email=email,
                )
                if created:
                    added_count += 1

            messages.success(
                request,
                f"Added {added_count} approved students. "
                f"Skipped {invalid_count} invalid rows."
            )

        except (UnicodeDecodeError, csv.Error):
            messages.error(
                request,
                "Could not read the CSV file. Use a valid UTF-8 CSV."
            )

        return redirect("manage_class_roster", class_id=class_id)

    roster = ClassRosterEntry.objects.filter(
        class_group=class_group,
    ).order_by("email")

    enrolled_students = class_group.members.all()

    return render(
        request,
        "accounts/manage_class_roster.html",
        {
            "class_group": class_group,
            "roster": roster,
            "enrolled_students": enrolled_students,
        },
    )


@login_required
def home(request):
    if hasattr(request.user, "teacherprofile"):
        context = get_professor_dashboard_context(
            request.user
        )

        return render(
            request,
            "accounts/professor_home.html",
            context,
        )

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

    class_id = request.GET.get("class_id")
    source_class = None

    # Validate classroom access.
    if class_id:
        if not re.fullmatch(r"[0-9a-fA-F]{24}", class_id):
            raise PermissionDenied

        source_class = get_object_or_404(Class, pk=class_id)

        if not source_class.members.filter(
            pk=request.user.pk
        ).exists():
            raise PermissionDenied

    # Initialize the project form.
    if request.method == "POST":
        form = ProjectForm(request.POST, user=request.user)
    else:
        form = ProjectForm(user=request.user)

    # Automatically select and lock the classroom.
    if source_class:
        form.initial["class_group"] = source_class.pk
        form.fields["class_group"].initial = source_class.pk
        form.fields["class_group"].disabled = True

    # Process submitted project information.
    if request.method == "POST" and form.is_valid():
        project = form.save(commit=False)
        project.creator = request.user

        if project.class_group:
            if not project.class_group.members.filter(
                id=request.user.id
            ).exists():
                raise PermissionDenied

        with transaction.atomic():
            project.save()

            # Save project interests and skill requirements.
            form.save_m2m()
            form.save_requirements(project)

            if project.class_group:
                team = Team.objects.create(
                    name=project.title,
                    class_group=project.class_group,
                )

                team.members.add(request.user)

                project.team = team
                project.save(update_fields=["team"])

            else:
                # Notify followers about independent projects.
                followers = Follow.objects.filter(
                    following=request.user
                )

                project_url = reverse(
                    "project_detail",
                    args=[project.id],
                )

                notification_message = (
                    f"{request.user.username} published "
                    f"a new project: '{project.title}'!"
                )

                for connection in followers:
                    Notification.objects.create(
                        recipient_id=connection.follower_id,
                        message=notification_message[:255],
                        link=project_url,
                    )

        messages.success(
            request,
            "Project created successfully!"
        )

        if source_class:
            return redirect(source_class.get_absolute_url())

        return redirect("discover")

    return render(
        request,
        "accounts/create_project.html",
        {
            "form": form,
            "core_skill_rows": form.core_skill_rows,
            "supporting_skill_rows": form.supporting_skill_rows,
            "is_edit": False,
            "source_class": source_class,
        },
    )



@login_required
def edit_project(request, project_id):
    project = get_object_or_404(Project, id=project_id)

    # Only the project creator can edit project settings.
    if project.creator_id != request.user.id:
        raise PermissionDenied

    # Classroom projects require current class enrollment.
    if project.class_group_id:
        if not project.class_group.members.filter(
            pk=request.user.pk
        ).exists():
            raise PermissionDenied

    # Count current project members.
    member_count = get_project_member_count(project)

    if request.method == "POST":
        form = ProjectForm(
            request.POST,
            instance=project,
            user=request.user,
        )
    else:
        form = ProjectForm(
            instance=project,
            user=request.user,
        )

    # Prevent changing the classroom after project creation.
    form.fields["class_group"].disabled = True
    form.fields["class_group"].help_text = (
        "The classroom cannot be changed after creating a project."
    )

    if request.method == "POST" and form.is_valid():

        if form.cleaned_data["max_members"] < member_count:
            form.add_error(
                "max_members",
                f"This project already has {member_count} members."
            )

        else:
            with transaction.atomic():
                project = form.save(commit=False)
                project.save()

                form.save_m2m()
                form.save_requirements(project)

                # Keep the classroom team name synchronized.
                if project.team_id:
                    team = project.team
                    team.name = project.title
                    team.save(update_fields=["name"])

            messages.success(
                request,
                "Project updated successfully!"
            )

            return redirect(
                "project_detail",
                project_id=project.id,
            )

    return render(
        request,
        "accounts/create_project.html",
        {
            "form": form,
            "core_skill_rows": form.core_skill_rows,
            "supporting_skill_rows": form.supporting_skill_rows,
            "is_edit": True,
            "project": project,
        },
    )



@login_required
@require_POST
def apply_to_project(request, project_id):
    if not StudentProfile.objects.filter(user=request.user).exists():
        raise PermissionDenied

    project = get_object_or_404(Project, id=project_id)

    if (
        project.class_group_id
        and project.creator_id != request.user.id
        and not project.class_group.members.filter(pk=request.user.pk).exists()
    ):
        raise Http404

    if project.creator_id == request.user.id:
        messages.error(
            request,
            "You cannot apply to your own project."
        )
        return redirect("project_detail", project_id=project.id)

    # Classroom projects must have an active project owner.
    if project.class_group_id:
        if not can_access_project_progress(
            project.creator,
            project,
        ):
            messages.error(
                request,
                "This classroom project is currently unavailable."
            )
            return redirect(
                "project_detail",
                project_id=project.id,
            )

    # Prevent existing team members from applying again.
    if can_access_project_progress(request.user, project):
        messages.info(
            request,
            "You are already a member of this project."
        )
        return redirect(
            "project_detail",
            project_id=project.id,
        )
    existing_application = ProjectApplication.objects.filter(
        project=project,
        applicant=request.user,
    ).first()

    if existing_application:
        if existing_application.status == "rejected":

                if project.class_group and not project.class_group.members.filter(
                    id=request.user.id
                ).exists():
                    messages.error(
                        request,
                        "You must belong to this class to reapply."
                    )
                    return redirect("project_detail", project_id=project.id)

                member_count = get_project_member_count(project)

                if member_count >= project.max_members:
                    messages.error(
                        request,
                        "This project is already full."
                    )
                    return redirect("project_detail", project_id=project.id)

                existing_application.status = "pending"
                existing_application.save(update_fields=["status"])

                Notification.objects.create(
                    recipient=project.creator,
                    message=(
                        f"📩 {request.user.username} has reapplied "
                        f"to your project '{project.title}'!"
                    ),
                    link=reverse("project_detail", args=[project.id]),
                )

                messages.success(
                    request,
                    "Your application has been submitted again!"
                )
                return redirect("project_detail", project_id=project.id)

        messages.info(
            request,
            "You already have an application for this project."
        )
        return redirect("project_detail", project_id=project.id)


    member_count = get_project_member_count(project)

    if member_count >= project.max_members:
        messages.error(
            request,
            "This project is already full."
        )
        return redirect("project_detail", project_id=project.id)

    try:
        with transaction.atomic():
            ProjectApplication.objects.create(
                project=project,
                applicant=request.user,
            )

            Notification.objects.create(
                recipient=project.creator,
                message=(
                    f"📩 {request.user.username} has applied to join "
                    f"your project '{project.title}'! "
                    "Review their application to decide whether "
                    "they can join your team."
                ),
                link=reverse("project_detail", args=[project.id]),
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

        if not can_access_project_progress(request.user, project):
            raise PermissionDenied

        if application.status != "pending":
            messages.error(
                request,
                "This application has already been reviewed."
            )
            return redirect("project_detail", project_id=project.id)

        if decision == "accept":
            # Make sure the applicant still belongs to the class.
            if project.class_group and not project.class_group.members.filter(
                id=application.applicant_id
            ).exists():
                messages.error(
                    request,
                    "This student is no longer enrolled in the class."
                )
                return redirect("project_detail", project_id=project.id)

            member_count = get_project_member_count(project)

            if member_count >= project.max_members:
                messages.error(
                    request,
                    "This project is already full."
                )
                return redirect("project_detail", project_id=project.id)

            application.status = "accepted"
            application.save(update_fields=["status"])

            # Add accepted students to their classroom team.
            if project.team:
                project.team.members.add(application.applicant)

            # Notify the student that they were accepted.
            Notification.objects.create(
                recipient=application.applicant,
                message=(
                    f"🎉 Congratulations! You've been accepted into "
                    f"'{project.title}'! You're officially part of the team. "
                    "Head over to My Teams to meet your teammates, "
                    "explore your workspace, and start collaborating!"
                ),
                link=reverse("my_teams"),
            )

            messages.success(
                request,
                "Application accepted!"
            )

        elif decision == "reject":
            application.status = "rejected"
            application.save(update_fields=["status"])

            # Notify the student that their application was rejected.
            Notification.objects.create(
                recipient=application.applicant,
                message=(
                    f"😭 Aww, sorry! Your application to "
                    f"'{project.title}' wasn't accepted this time. "
                    "Don't be discouraged! Teams may have limited spots "
                    "or different project needs. "
                    "You can explore other projects and find another team!"
                ),
                link=reverse("discover"),
            )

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




@login_required
def project_chat(request, project_id):
    """Private chat for current project team members."""

    project = get_object_or_404(
        Project,
        id=project_id,
    )

    if not can_access_project_progress(request.user, project):
        raise PermissionDenied(
            "You are not a member of this project's chat."
        )

    # Send a message.
    if request.method == "POST":
        message_text = request.POST.get("message", "").strip()

        if message_text and len(message_text) <= 2000:
            ProjectChatMessage.objects.create(
                project=project,
                sender=request.user,
                body=message_text,
            )

            chat_url = reverse(
                "project_chat",
                args=[project.id],
            )

            if request.GET.get("from") == "messages":
                chat_url += "?from=messages"

            return redirect(chat_url)

        messages.error(
            request,
            "Please enter a message between 1 and 2000 characters."
        )

    # Load the conversation.
    chat_messages = ProjectChatMessage.objects.filter(
        project=project,
    ).select_related("sender").order_by("created_at", "pk")

    # Load current classroom team members.
    if project.class_group_id is not None:
        enrolled_ids = list(
            project.class_group.members.values_list(
                "id", flat=True
            )
        )

        chat_members = project.team.members.filter(
            id__in=enrolled_ids
        ).order_by("username")

    # Load independent project members.
    else:
        chat_members = [project.creator]

        accepted_applications = ProjectApplication.objects.filter(
            project=project,
            status="accepted",
        ).select_related("applicant")

        for application in accepted_applications:
            if application.applicant_id != project.creator_id:
                chat_members.append(application.applicant)

    return render(
        request,
        "accounts/project_chat.html",
        {
            "project": project,
            "chat_messages": chat_messages,
            "chat_members": chat_members,
        },
    )

def remove_project_membership(project, member):
    """Remove a member without deleting their historical work."""

    with transaction.atomic():

        if project.class_group_id and project.team_id:
            if project.team.class_group_id != project.class_group_id:
                raise PermissionDenied

            project.team.members.remove(member)

        ProjectApplication.objects.filter(
            project=project,
            applicant=member,
            status__in=["accepted", "pending"],
        ).update(status="rejected")


@login_required
@require_POST
def remove_project_member(request, project_id, username):

    project = get_object_or_404(Project, pk=project_id)

    if project.creator_id != request.user.id:
        raise PermissionDenied

    if not can_access_project_progress(request.user, project):
        raise PermissionDenied

    member = get_object_or_404(
        get_user_model(),
        username=username,
    )

    # The project owner cannot remove themselves.
    if member.pk == project.creator_id:
        messages.error(
            request,
            "You cannot remove the project owner."
        )
        return redirect("project_detail", project_id=project.id)

    if not can_access_project_progress(member, project):
        messages.error(
            request,
            "This student is not a current team member."
        )
        return redirect("project_detail", project_id=project.id)

    remove_project_membership(project, member)

    messages.success(
        request,
        f"{member.username} was removed from the team."
    )

    return redirect("project_detail", project_id=project.id)


@login_required
@require_POST
def leave_project(request, project_id):

    project = get_object_or_404(Project, pk=project_id)

    if project.creator_id == request.user.id:
        messages.error(
            request,
            "The project owner cannot leave their own project."
        )
        return redirect("project_detail", project_id=project.id)

    if not can_access_project_progress(request.user, project):
        raise PermissionDenied

    remove_project_membership(project, request.user)

    messages.success(
        request,
        f"You have left '{project.title}'."
    )

    return redirect("my_teams")


@login_required
@require_POST
def delete_project(request, project_id):
    """Allow only the project creator to delete a project."""

    project = get_object_or_404(
        Project,
        id=project_id,
    )

    if project.creator_id != request.user.id:
        raise PermissionDenied(
            "Only the project creator can delete this project."
        )

    # Require current classroom and team membership.
    if not can_access_project_progress(request.user, project):
        raise PermissionDenied(
            "You no longer have permission to delete this project."
        )

    project_title = project.title

    # Preserve the associated classroom team before deleting.
    linked_team = project.team if project.team_id else None

    with transaction.atomic():
        project.delete()

        # Remove the associated classroom team.
        if linked_team:
            linked_team.delete()

    messages.success(
        request,
        f"'{project_title}' was deleted successfully."
    )

    return redirect("my_teams")


@login_required
@require_POST
def send_friend_request(request, username):
    recipient_profile = get_object_or_404(
        StudentProfile,
        user__username=username,
    )

    recipient = recipient_profile.user

    profile_url = reverse(
        "student_public_profile",
        args=[recipient.username],
    )

    # Prevent users from adding themselves.
    if recipient == request.user:
        messages.error(
            request,
            "You cannot send yourself a friend request."
        )
        return redirect(profile_url)

    # Check for an existing request in either direction.
    existing_request = FriendRequest.objects.filter(
        Q(sender=request.user, recipient=recipient)
        | Q(sender=recipient, recipient=request.user)
    ).first()


    if existing_request:
        if existing_request.status == "accepted":
            messages.info(request, "You are already friends.")
            return redirect(profile_url)

        elif existing_request.status == "pending":
            messages.info(request, "A friend request is already pending.")
            return redirect(profile_url)

        elif existing_request.status == "rejected":
            cooldown = existing_request.updated_at + timedelta(seconds=25)

            if timezone.now() < cooldown:
                messages.info(
                    request,
                    "Please wait a bit before sending another request."
                )
                return redirect(profile_url)

            existing_request.sender = request.user
            existing_request.recipient = recipient
            existing_request.status = "pending"
            existing_request.save(
                update_fields=[
                    "sender",
                    "recipient",
                    "status",
                    "updated_at",
                ]
            )

    else:
        FriendRequest.objects.create(
            sender=request.user,
            recipient=recipient,
            status="pending",
        )

    Notification.objects.create(
        recipient=recipient,
        message=f"{request.user.username} sent you a friend request.",
        link=reverse(
            "student_public_profile",
            args=[request.user.username],
        ),
    )

    messages.success(request, "Friend request sent!")

    return redirect(profile_url)



@login_required
@require_POST
def respond_friend_request(request, request_id):
    friend_request = get_object_or_404(
        FriendRequest,
        id=request_id,
        recipient=request.user,
        status="pending",
    )

    decision = request.POST.get("decision")

    if decision == "accept":
        friend_request.status = "accepted"

        Notification.objects.create(
            recipient=friend_request.sender,
            message=f"{request.user.username} accepted your friend request.",
            link=reverse(
                "student_public_profile",
                args=[request.user.username],
            ),
        )

        messages.success(request, "Friend request accepted!")

    elif decision == "reject":
        friend_request.status = "rejected"

        messages.info(request, "Friend request declined.")

    else:
        messages.error(request, "Invalid request.")

        return redirect(
            "student_public_profile",
            username=friend_request.sender.username,
        )

    friend_request.save(
        update_fields=["status", "updated_at"]
    )

    return redirect(
        "student_public_profile",
        username=friend_request.sender.username,
    )


@login_required
@require_POST
def remove_friend(request, username):
    student_profile = get_object_or_404(
        StudentProfile,
        user__username=username,
    )

    other_user = student_profile.user

    friend_request = FriendRequest.objects.filter(
        Q(sender=request.user, recipient=other_user)
        | Q(sender=other_user, recipient=request.user),
        status="accepted",
    ).first()

    if friend_request:
        friend_request.delete()
        messages.success(request, "Friend removed.")
    else:
        messages.info(request, "You are not currently friends.")

    return redirect(
        "student_public_profile",
        username=username,
    )


@login_required
@require_POST
def cancel_friend_request(request, username):
    student_profile = get_object_or_404(
        StudentProfile,
        user__username=username,
    )

    friend_request = FriendRequest.objects.filter(
        sender=request.user,
        recipient=student_profile.user,
        status="pending",
    ).first()

    if friend_request:
        friend_request.delete()
        messages.success(request, "Friend request cancelled.")
    else:
        messages.info(request, "No pending friend request found.")

    return redirect(
        "student_public_profile",
        username=username,
    )



@login_required
@require_POST
def follow_student(request, username):
    student_profile = get_object_or_404(
        StudentProfile,
        user__username=username,
    )

    student = student_profile.user

    if student == request.user:
        messages.error(request, "You cannot follow yourself.")

        return redirect(
            "student_public_profile",
            username=username,
        )

    follow, created = Follow.objects.get_or_create(
        follower=request.user,
        following=student,
    )

    if created:
        Notification.objects.create(
            recipient=student,
            message=f"{request.user.username} started following you!",
            link=reverse(
                "student_public_profile",
                args=[request.user.username],
            ),
        )

        messages.success(
            request,
            f"You are now following {student.username}."
        )

    return redirect(
        "student_public_profile",
        username=username,
    )



@login_required
@require_POST
def unfollow_student(request, username):
    student_profile = get_object_or_404(
        StudentProfile,
        user__username=username,
    )

    Follow.objects.filter(
        follower=request.user,
        following=student_profile.user,
    ).delete()

    messages.success(
        request,
        f"You unfollowed {username}."
    )

    return redirect(
        "student_public_profile",
        username=username,
    )


@login_required
@require_POST
def start_conversation(request, username):

    if not StudentProfile.objects.filter(
        user=request.user
    ).exists():
        raise PermissionDenied

    student_profile = get_object_or_404(
        StudentProfile,
        user__username=username,
    )

    recipient = student_profile.user

    if recipient.id == request.user.id:
        messages.error(
            request,
            "You cannot message yourself."
        )
        return redirect(
            "student_public_profile",
            username=username,
        )

    # Check whether the students are already friends.
    are_friends = FriendRequest.objects.filter(
        Q(sender=request.user, recipient=recipient)
        | Q(sender=recipient, recipient=request.user),
        status="accepted",
    ).exists()

    # Keep participant IDs in a consistent order.
    participant_one, participant_two = sorted(
        [request.user, recipient],
        key=lambda user: str(user.pk),
    )

    conversation, created = (
        PrivateConversation.objects.get_or_create(
            participant_one=participant_one,
            participant_two=participant_two,
            defaults={
                "requested_by": request.user,
                "status": (
                    "accepted" if are_friends else "pending"
                ),
            },
        )
    )

    if conversation.status == "accepted":
        return redirect(
            "private_conversation",
            conversation_id=conversation.id,
        )

    if created:
        Notification.objects.create(
            recipient=recipient,
            message=(
                f"{request.user.username} "
                "sent you a message request."
            ),
            link=reverse(
                "private_conversation",
                args=[conversation.id],
            ),
        )

        messages.success(
            request,
            "Message request sent!"
        )

    elif conversation.status == "pending":
        messages.info(
            request,
            "A message request is already pending."
        )

    elif conversation.status == "rejected":
        messages.info(
            request,
            "This message request was declined."
        )

    return redirect(
        "private_conversation",
        conversation_id=conversation.id,
    )


@login_required
def private_conversation(request, conversation_id):

    conversation = get_object_or_404(
        PrivateConversation.objects.filter(
            Q(participant_one=request.user)
            | Q(participant_two=request.user)
        ),
        id=conversation_id,
    )

    if conversation.participant_one_id == request.user.id:
        other_user = conversation.participant_two
    else:
        other_user = conversation.participant_one

    is_requester = (
        conversation.requested_by_id == request.user.id
    )

    if request.method == "POST":

        if conversation.status != "accepted":
            raise PermissionDenied

        body = request.POST.get("body", "").strip()

        if not body:
            messages.error(
                request,
                "Please enter a message."
            )

        elif len(body) > 2000:
            messages.error(
                request,
                "Messages cannot exceed 2000 characters."
            )

        else:
            with transaction.atomic():
                PrivateMessage.objects.create(
                    conversation=conversation,
                    sender=request.user,
                    body=body,
                )

                conversation.save(
                    update_fields=["updated_at"]
                )

                chat_url = reverse(
                    "private_conversation",
                    args=[conversation.id],
                )

                if request.GET.get("from") == "messages":
                    chat_url += "?from=messages"

                return redirect(chat_url)

    chat_messages = PrivateMessage.objects.none()

    if conversation.status == "accepted":

        # Mark incoming messages as read.
        PrivateMessage.objects.filter(
            conversation=conversation,
            is_read=False,
        ).exclude(
            sender=request.user,
        ).update(
            is_read=True,
        )

        chat_messages = PrivateMessage.objects.filter(
            conversation=conversation,
        ).order_by("created_at", "pk")

    return render(
        request,
        "accounts/private_conversation.html",
        {
            "conversation": conversation,
            "other_user": other_user,
            "chat_messages": chat_messages,
            "is_requester": is_requester,
        },
    )


@login_required
@require_POST
def respond_message_request(request, conversation_id):

    conversation = get_object_or_404(
        PrivateConversation.objects.filter(
            Q(participant_one=request.user)
            | Q(participant_two=request.user)
        ),
        id=conversation_id,
        status="pending",
    )

    chat_url = reverse(
        "private_conversation",
        args=[conversation.id],
    )

    if request.GET.get("from") == "messages":
        chat_url += "?from=messages"

    # Only the recipient can respond.
    if conversation.requested_by_id == request.user.id:
        raise PermissionDenied

    decision = request.POST.get("decision")

    if decision not in ("accept", "reject"):
        messages.error(request, "Invalid response.")

        return redirect(chat_url)

    new_status = (
        "accepted" if decision == "accept" else "rejected"
    )

    with transaction.atomic():

        updated = PrivateConversation.objects.filter(
            id=conversation.id,
            status="pending",
        ).update(
            status=new_status,
            updated_at=timezone.now(),
        )

        if updated:
            if decision == "accept":
                Notification.objects.create(
                    recipient=conversation.requested_by,
                    message=(
                        f"{request.user.username} "
                        "accepted your message request!"
                    ),
                    link=reverse(
                        "private_conversation",
                        args=[conversation.id],
                    ),
                )

                messages.success(
                    request,
                    "Message request accepted!"
                )

            else:
                messages.info(
                    request,
                    "Message request declined."
                )

        return redirect(chat_url)

@login_required
def messages_dashboard(request):
    if not StudentProfile.objects.filter(
        user=request.user
    ).exists():
        raise PermissionDenied

    private_chats = []
    group_chats = []
    message_requests = []

    unread_count = 0
    incoming_request_count = 0

    # Private conversations belonging to the current user.
    conversations = PrivateConversation.objects.filter(
        Q(participant_one=request.user)
        | Q(participant_two=request.user)
    ).order_by("-updated_at")

    for conversation in conversations:

        if conversation.participant_one_id == request.user.id:
            other_user = conversation.participant_two
        else:
            other_user = conversation.participant_one

        if conversation.status == "accepted":

            latest_message = PrivateMessage.objects.filter(
                conversation=conversation
            ).order_by("-created_at", "-pk").first()

            unread = PrivateMessage.objects.filter(
                conversation=conversation,
                is_read=False,
            ).exclude(
                sender=request.user
            ).count()

            unread_count += unread

            private_chats.append({
                "conversation": conversation,
                "other_user": other_user,
                "latest_message": latest_message,
                "unread": unread,
            })

        elif conversation.status == "pending":

            is_incoming = (
                conversation.requested_by_id != request.user.id
            )

            if is_incoming:
                incoming_request_count += 1

            message_requests.append({
                "conversation": conversation,
                "other_user": other_user,
                "is_incoming": is_incoming,
            })

    # Independent projects the student owns or has joined.
    accepted_project_ids = list(
        ProjectApplication.objects.filter(
            applicant=request.user,
            status="accepted",
        ).values_list("project_id", flat=True)
    )

    independent_projects = Project.objects.filter(
        Q(creator=request.user)
        | Q(pk__in=accepted_project_ids),
        class_group__isnull=True,
    )

    # Classroom projects require both class and team membership.
    enrolled_class_ids = list(
        Class.objects.filter(
            members=request.user
        ).values_list("pk", flat=True)
    )

    classroom_team_ids = list(
        Team.objects.filter(
            members=request.user,
            class_group_id__in=enrolled_class_ids,
        ).values_list("pk", flat=True)
    )

    classroom_projects = Project.objects.filter(
        class_group_id__in=enrolled_class_ids,
        team_id__in=classroom_team_ids,
    )

    projects = (
        list(independent_projects)
        + list(classroom_projects)
    )

    for project in projects:

        latest_message = ProjectChatMessage.objects.filter(
            project=project
        ).order_by("-created_at", "-pk").first()

        group_chats.append({
            "project": project,
            "latest_message": latest_message,
            "last_activity": (
                latest_message.created_at
                if latest_message
                else project.created_at
            ),
        })

    group_chats.sort(
        key=lambda chat: chat["last_activity"],
        reverse=True,
    )

    return render(
        request,
        "accounts/messages_dashboard.html",
        {
            "private_chats": private_chats,
            "group_chats": group_chats,
            "message_requests": message_requests,
            "unread_count": unread_count,
            "incoming_request_count": incoming_request_count,
        },
    )

@login_required
def create_progress_update(request, project_id):
    project = get_object_or_404(
        Project,
        pk=project_id,
    )

    if not can_access_project_progress(request.user, project):
        raise PermissionDenied

    if request.method == "POST":
        form = ProjectProgressUpdateForm(request.POST)

        if form.is_valid():
            update = form.save(commit=False)
            update.project = project
            update.author = request.user
            update.save()

            messages.success(
                request,
                "Progress update added successfully."
            )

            return redirect(
                "project_workspace",
                project_id=project.pk,
            )

    else:
        form = ProjectProgressUpdateForm()

    return render(
        request,
        "accounts/progress_update_form.html",
        {
            "project": project,
            "form": form,
            "is_edit": False,
        },
    )

@login_required
def edit_progress_update(request, project_id, update_id):
    project = get_object_or_404(
        Project,
        pk=project_id,
    )

    if not can_access_project_progress(request.user, project):
        raise PermissionDenied

    update = get_object_or_404(
        ProjectProgressUpdate,
        pk=update_id,
        project=project,
    )

    if not can_manage_progress_update(request.user, update):
        raise PermissionDenied

    if request.method == "POST":
        form = ProjectProgressUpdateForm(
            request.POST,
            instance=update,
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                "Progress update saved successfully."
            )

            return redirect(
                "project_workspace",
                project_id=project.pk,
            )

    else:
        form = ProjectProgressUpdateForm(
            instance=update,
        )

    return render(
        request,
        "accounts/progress_update_form.html",
        {
            "project": project,
            "form": form,
            "update": update,
            "is_edit": True,
        },
    )

@login_required
@require_POST
def delete_progress_update(request, project_id, update_id):
    project = get_object_or_404(
        Project,
        pk=project_id,
    )

    if not can_access_project_progress(request.user, project):
        raise PermissionDenied

    update = get_object_or_404(
        ProjectProgressUpdate,
        pk=update_id,
        project=project,
    )

    if not can_manage_progress_update(request.user, update):
        raise PermissionDenied

    update.delete()

    messages.success(
        request,
        "Progress update deleted successfully."
    )

    return redirect(
        "project_workspace",
        project_id=project.pk,
    )