from django.contrib.auth.models import User
from django.conf import settings
from django.db import models


class Skill(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name

class Interest(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name

class StudentProfile(models.Model):
    GRADE_LEVELS = [
        ("FR", "Freshman"),
        ("SO", "Sophomore"),
        ("JU", "Junior"),
        ("SE", "Senior"),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    grade_level = models.CharField(
        max_length=2,
        choices=GRADE_LEVELS,
        default="FR"
    )
    experience = models.TextField(blank=True)
    skills = models.ManyToManyField("Skill", through="StudentSkill", blank=True)
    interests = models.ManyToManyField("Interest", blank=True)
    
    def __str__(self):
        return self.user.get_full_name() or self.user.username

class StudentSkill(models.Model):
    LEVELS = [(1, "Beginner"), (2, "Intermediate"), (3, "Advanced")]

    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE)
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE)
    level = models.IntegerField(choices=LEVELS, default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["student", "skill"], name="unique_student_skill")
        ]

    def __str__(self):
        return f"{self.student} - {self.skill} ({self.get_level_display()})"

class TeacherProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)

    def __str__(self):
        return self.user.get_full_name() or self.user.username

class Project(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField()
    interests = models.ManyToManyField(
        "Interest",
        blank=True,
        related_name="projects",
    )

    creator = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="created_projects"
    )

    class_group = models.ForeignKey(
        "boards.Class",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="projects"
    )

    team = models.OneToOneField(
        "boards.Team",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="project",
    )

    max_members = models.PositiveIntegerField(default=4)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title
    
class ProjectSkillRequirement(models.Model):
    LEVELS = StudentSkill.LEVELS

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="skill_requirements",
    )
    skill = models.ForeignKey(
        Skill,
        on_delete=models.CASCADE,
        related_name="project_requirements",
    )
    min_level = models.IntegerField(choices=LEVELS, default=1)
    is_core = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["project", "skill"],
                name="unique_project_skill_requirement",
            )
        ]
    
    def __str__(self):
        return f"{self.project.title} - {self.skill.name}"



class ProjectApplication(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("accepted", "Accepted"),
        ("rejected", "Rejected"),
    ]

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="applications",
    )

    applicant = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="project_applications",
    )

    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default="pending",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["project", "applicant"],
                name="unique_project_application",
            )
        ]


class CalendarEvent(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="calendar_events",
    )

    title = models.CharField(max_length=200)

    date = models.DateField()

    description = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["date", "title"]

    def __str__(self):
        return f"{self.title} - {self.date}"


    
class ProjectChatMessage(models.Model):
    """A message sent in a project's private group chat."""

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="chat_messages",
    )

    sender = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="project_chat_messages",
    )

    body = models.TextField(max_length=2000)

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.sender.username} - {self.project.title}"



class FriendRequest(models.Model):
    """A friend request between two students."""

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("accepted", "Accepted"),
        ("rejected", "Rejected"),
    ]

    sender = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="sent_friend_requests",
    )

    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="received_friend_requests",
    )

    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default="pending",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["sender", "recipient"],
                name="unique_friend_request",
            ),
        ]

    def __str__(self):
        return (
            f"{self.sender.username} → "
            f"{self.recipient.username} ({self.status})"
        )


class Follow(models.Model):
    follower = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="following_connections",
    )

    following = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="follower_connections",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["follower", "following"],
                name="unique_student_follow",
            ),
        ]

    def __str__(self):
        return (
            f"{self.follower.username} follows "
            f"{self.following.username}"
        )


class PrivateConversation(models.Model):
    """A private conversation between two students."""

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("accepted", "Accepted"),
        ("rejected", "Rejected"),
    ]

    participant_one = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="private_conversations_one",
    )

    participant_two = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="private_conversations_two",
    )

    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="requested_conversations",
    )

    status = models.CharField(
        max_length=10,
        choices=STATUS_CHOICES,
        default="pending",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["participant_one", "participant_two"],
                name="unique_private_conversation",
            ),
        ]

    def __str__(self):
        return (
            f"{self.participant_one.username} - "
            f"{self.participant_two.username}"
        )


class PrivateMessage(models.Model):
    """An individual message in a private conversation."""

    conversation = models.ForeignKey(
        PrivateConversation,
        on_delete=models.CASCADE,
        related_name="chat_messages",
    )

    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sent_private_messages",
    )

    body = models.TextField(max_length=2000)

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.sender.username}: {self.body[:50]}"

class ProjectProgressUpdate(models.Model):
    """A progress update shared within a project team."""

    STATUS_CHOICES = [
        ("planned", "Planned"),
        ("in_progress", "In Progress"),
        ("completed", "Completed"),
        ("blocked", "Blocked"),
    ]

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="progress_updates",
    )

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="project_progress_updates",
    )

    title = models.CharField(max_length=200)

    description = models.TextField(max_length=5000)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="planned",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.project.title} - {self.title}"