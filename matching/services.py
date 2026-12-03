from dataclasses import dataclass, field
from django.db.models import Prefetch
from django.urls import reverse

from accounts.models import (
    Project,
    ProjectApplication,
    ProjectSkillRequirement,
    StudentProfile,
    StudentSkill,
)

SUPPORTING_BASE = 10
SUPPORTING_LEVEL_BONUS = 2
CORE_LEVEL_BONUS = 1
INTEREST_MATCH_BONUS = 3
LEARNING_GOAL_BONUS = 6


@dataclass
class MatchResult:
    student: StudentProfile
    eligible: bool
    score: int
    supporting_total: int = 0
    missing_core: list = field(default_factory = list)
    matched_supporting: list = field(default_factory=list)
    core_skill_gaps: list = field(default_factory=list)

    @property
    def label(self):
        if not self.eligible:
            return "Missing core: " + ", ".join(self.missing_core)
        return (
            f"Meets all core skills, fits "
            f"{len(self.matched_supporting)} of {self.supporting_total} supporting"
        )


@dataclass
class ProjectGroupRecommendation:
    project: Project
    score: int
    skill_match: MatchResult
    matched_interests: list = field(default_factory=list)
    learning_goal_match: bool = False

    @property
    def missing_core(self):
        return self.skill_match.missing_core

    @property
    def matched_supporting(self):
        return self.skill_match.matched_supporting

def _levels_by_student(students):
    """One query: {student_id: {skill_id: level}}."""
    levels = {}
    for row in StudentSkill.objects.filter(student__in=students):
        levels.setdefault(row.student_id, {})[row.skill_id] = row.level
    return levels

def _open_supporting(requirements, member_levels):
    """Supporting requirements nobody on the team covers yet."""
    open_reqs = []
    for req in requirements:
        if req.is_core:
            continue
        covered = any(
            lv.get(req.skill.pk, 0) >= req.min_level for lv in member_levels
        )
        if not covered:
            open_reqs.append(req)
    return open_reqs

def _score(student, student_levels, requirements, open_supporting):
    score = 0
    missing_core = []
    core_skill_gaps = []
    for req in requirements:
        if not req.is_core:
            continue
        level = student_levels.get(req.skill.pk, 0)
        if level >= req.min_level:
            score += CORE_LEVEL_BONUS * (level - req.min_level)
        else:
            missing_core.append(req.skill.name)
            core_skill_gaps.append(
                {
                    "skill": req.skill.name,
                    "student_level": level,
                    "student_level_label": dict(StudentSkill.LEVELS).get(
                        level,
                        "Not listed",
                    ),
                    "required_level": req.min_level,
                    "required_level_label": dict(StudentSkill.LEVELS)[
                        req.min_level
                    ],
                }
            )

    matched = []
    for req in open_supporting:
        level = student_levels.get(req.skill.pk, 0)
        if level >= req.min_level:
            score += SUPPORTING_BASE + SUPPORTING_LEVEL_BONUS * (level - req.min_level)
            matched.append(req.skill.name)

    return MatchResult(
        student=student,
        eligible=not missing_core,
        score=score,
        supporting_total=len(open_supporting),
        missing_core=missing_core,
        matched_supporting=matched,
        core_skill_gaps=core_skill_gaps,
    )

def rank_candidates(candidates, requirements, team_members=()):
    team_members = list(team_members)
    member_ids = {m.pk for m in team_members}
    candidates = list(candidates)
    requirements = list(requirements)
    
    candidates = [candidate for candidate in candidates if candidate.pk not in member_ids]

    levels = _levels_by_student(candidates + team_members)
    member_levels = [levels.get(m.pk, {}) for m in team_members]
    open_supporting = _open_supporting(requirements, member_levels)

    results = [
        _score(c, levels.get(c.pk, {}), requirements, open_supporting)
        for c in candidates
    ]
    results.sort(key=lambda r: (not r.eligible, -r.score, str(r.student)))
    return results

def rank_project_candidates(project, candidates, team_members=()):
    requirements = ProjectSkillRequirement.objects.filter(
        project=project
    ).select_related("skill")

    return rank_candidates(candidates, requirements, team_members)

def rank_teams_for_student(student, teams):
    scored = []
    for team, requirements, members in teams:
        results = rank_candidates([student], requirements, members)
        if results:
            scored.append((team, results[0]))
    scored.sort(key=lambda pair: (not pair[1].eligible, -pair[1].score))
    return scored


def rank_project_groups_for_student(profile, learning_goal_skill=None, limit=5):
    projects = list(
        Project.objects.select_related("creator", "class_group")
        .prefetch_related(
            "interests",
            "skill_requirements__skill",
            Prefetch(
                "applications",
                queryset=ProjectApplication.objects.filter(status="accepted")
                .select_related("applicant"),
            ),
        )
        .order_by("-created_at")
    )

    if not projects:
        return []

    previous_application_project_ids = set(
        ProjectApplication.objects.filter(
            applicant=profile.user,
            project__in=projects,
        ).values_list("project_id", flat=True)
    )
    accepted_user_ids = {
        application.applicant_id
        for project in projects
        for application in project.applications.all()
    }
    accepted_user_ids.update(project.creator_id for project in projects)
    member_profiles = StudentProfile.objects.filter(
        user_id__in=accepted_user_ids
    ).prefetch_related("studentskill_set")
    profiles_by_user_id = {}
    for member_profile in member_profiles:
        profiles_by_user_id.setdefault(member_profile.user_id, []).append(
            member_profile
        )

    student_interest_ids = set(
        profile.interests.values_list("id", flat=True)
    )
    recommendations = []

    for project in projects:
        if project.creator_id == profile.user_id:
            continue
        if project.pk in previous_application_project_ids:
            continue

        accepted_members = list(project.applications.all())
        if len(accepted_members) + 1 >= project.max_members:
            continue

        if project.class_group and not project.class_group.members.filter(
            pk=profile.user_id
        ).exists():
            continue

        member_user_ids = {project.creator_id}
        member_user_ids.update(
            application.applicant_id for application in accepted_members
        )
        if profile.user_id in member_user_ids:
            continue

        team_members = [
            member
            for user_id in member_user_ids
            for member in profiles_by_user_id.get(user_id, [])
        ]
        requirements = list(
            project.skill_requirements.select_related("skill").all()
        )
        skill_matches = rank_candidates(
            [profile],
            requirements,
            team_members=team_members,
        )
        if not skill_matches:
            continue

        skill_match = skill_matches[0]
        project_interests = list(project.interests.all())
        matched_interests = sorted(
            interest.name
            for interest in project_interests
            if interest.pk in student_interest_ids
        )
        learning_goal_match = bool(
            learning_goal_skill
            and any(
                requirement.skill_id == learning_goal_skill.pk
                for requirement in requirements
            )
        )
        score = (
            skill_match.score
            + len(matched_interests) * INTEREST_MATCH_BONUS
            + (LEARNING_GOAL_BONUS if learning_goal_match else 0)
        )
        recommendations.append(
            ProjectGroupRecommendation(
                project=project,
                score=score,
                skill_match=skill_match,
                matched_interests=matched_interests,
                learning_goal_match=learning_goal_match,
            )
        )

    recommendations.sort(
        key=lambda result: (
            -result.score,
            not result.skill_match.eligible,
            result.project.title.lower(),
        )
    )
    return recommendations[:limit]


def serialize_project_group_recommendations(
    recommendations,
    learning_goal_skill=None,
):
    return [
        {
            "project_id": str(result.project.pk),
            "title": result.project.title,
            "url": reverse(
                "project_detail",
                kwargs={"project_id": str(result.project.pk)},
            ),
            "score": result.score,
            "matched_supporting_skills": result.matched_supporting,
            "matched_interests": result.matched_interests,
            "learning_goal": (
                learning_goal_skill.name
                if learning_goal_skill and result.learning_goal_match
                else None
            ),
            "missing_core_skills": result.missing_core,
            "core_skill_warning": bool(result.missing_core),
            "core_skill_gaps": result.skill_match.core_skill_gaps,
        }
        for result in recommendations
    ]
