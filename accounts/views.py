
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from boards.models import Class

from .forms import (
    StudentProfileForm,
    StudentSignUpForm,
    ClassForm,
    ProjectForm,
)
from .models import StudentProfile, Project, ProjectApplication
from matching.services import rank_candidates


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
        return JsonResponse(
            {"error": "Unable to generate suggestions right now."},
            status=502,
        )


@login_required
def discover(request):
    projects = list(
        Project.objects.filter(
            Q(class_group__isnull=True)
            | Q(class_group__members=request.user)
        )
        .select_related("creator", "class_group")
        .distinct()
        .order_by("-created_at")
    )

    sort_by_match = request.GET.get("sort") == "match"
    student_profile = StudentProfile.objects.filter(user=request.user).first()

    if student_profile:
        for project in projects:
            requirements = project.skill_requirements.select_related("skill")
            accepted_member_ids = project.applications.filter(
                status="accepted"
            ).values_list("applicant_id", flat=True)
            team_members = StudentProfile.objects.filter(
                user_id__in=[project.creator_id, *accepted_member_ids]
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
                project.match_result is None or not project.match_result.eligible,
                -project.match_result.score if project.match_result else 0,
            )
        )

    return render(
        request,
        "accounts/discover.html",
        {
            "projects": projects,
            "sort_by_match": sort_by_match and student_profile is not None,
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

    if (
        project.class_group_id
        and project.creator_id != request.user.id
        and not project.class_group.members.filter(pk=request.user.pk).exists()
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

    accepted_members = project.applications.filter(
        status="accepted"
    ).select_related("applicant")

    is_project_member = accepted_members.filter(
        applicant=request.user
    ).exists()
    can_view_candidates = (
        project.creator_id == request.user.id or is_project_member
    )
    can_edit_project = project.creator_id == request.user.id or is_project_member
    candidate_matches = []
    sort_candidates_by_match = request.GET.get("candidate_sort") == "match"

    if can_view_candidates:
        active_applicant_ids = project.applications.filter(
            status__in=["pending", "accepted"],
        ).values_list("applicant_id", flat=True)
        candidate_profiles = StudentProfile.objects.exclude(
            user=project.creator,
        ).exclude(user_id__in=active_applicant_ids)

        if project.class_group_id:
            candidate_profiles = candidate_profiles.filter(
                user__enrolled_classes=project.class_group,
            )

        candidates = list(candidate_profiles.select_related("user"))
        team_members = list(
            StudentProfile.objects.filter(
                user__in=[
                    project.creator,
                    *accepted_members.values_list("applicant", flat=True),
                ]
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
            "core_skills": core_skills,
            "supporting_skills": supporting_skills,
            "applications": applications,
            "accepted_members": accepted_members,
            "member_count": member_count,
            "user_application": user_application,
            "candidate_matches": candidate_matches,
            "can_view_candidates": can_view_candidates,
            "can_edit_project": can_edit_project,
            "sort_candidates_by_match": sort_candidates_by_match,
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
    )

    return render(
        request,
        "accounts/professor_classes.html",
        {"classes": classes},
    )


@login_required
def home(request):
    if hasattr(request.user, "teacherprofile"):
        return redirect("professor_classes")

    return redirect("discover")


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
            with transaction.atomic():
                project = form.save(commit=False)
                project.creator = request.user
                project.save()
                form.save_m2m()
                form.save_requirements(project)

            return redirect("discover")
    else:
        form = ProjectForm(user=request.user)

    return render(
        request,
        "accounts/create_project.html",
        {
            "form": form,
            "core_skill_rows": form.core_skill_rows,
            "supporting_skill_rows": form.supporting_skill_rows,
            "is_edit": False,
        },
    )


@login_required
def edit_project(request, project_id):
    project = get_object_or_404(Project, id=project_id)
    is_member = ProjectApplication.objects.filter(
        project=project,
        applicant=request.user,
        status="accepted",
    ).exists()
    if project.creator_id != request.user.id and not is_member:
        raise PermissionDenied

    if request.method == "POST":
        form = ProjectForm(
            request.POST,
            instance=project,
            user=request.user,
        )
        if form.is_valid():
            with transaction.atomic():
                project = form.save(commit=False)
                project.save()
                form.save_m2m()
                form.save_requirements(project)
            return redirect("project_detail", project_id=project.id)
    else:
        form = ProjectForm(instance=project, user=request.user)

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
