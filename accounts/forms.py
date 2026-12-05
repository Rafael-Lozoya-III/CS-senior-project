from django import forms
from django.db.models import Q
from boards.models import Class
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import (
    CalendarEvent,
    Interest,
    Project,
    ProjectProgressUpdate,
    ProjectSkillRequirement,
    Skill,
    StudentProfile,
    StudentSkill,
)


class StudentProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)

    interests = forms.ModelMultipleChoiceField(
        queryset=Interest.objects.all().order_by("name"),
        widget=forms.CheckboxSelectMultiple,
        required=False,
    )

    class Meta:
        model = StudentProfile
        fields = ["grade_level", "experience", "interests"]
        labels = {
            "experience": "About Me",
        }
        widgets = {
            "experience": forms.Textarea(attrs={
                "rows": 5,
                "placeholder": "Tell others about yourself...",
            }),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user")
        super().__init__(*args, **kwargs)

        self.user = user
        self.fields["first_name"].initial = user.first_name
        self.fields["last_name"].initial = user.last_name

        self.skill_fields = []

        for skill in Skill.objects.all().order_by("name"):
            field_name = f"skill_{skill.id}"

            self.fields[field_name] = forms.TypedChoiceField(
                label=skill.name,
                choices=[
                    ("", "Not selected"),
                    (1, "Beginner"),
                    (2, "Intermediate"),
                    (3, "Advanced"),
                ],
                coerce=int,
                empty_value=None,
                required=False,
            )

            self.skill_fields.append(self[field_name])

            if self.instance.pk:
                student_skill = self.instance.studentskill_set.filter(
                    skill=skill
                ).first()

                if student_skill:
                    self.fields[field_name].initial = student_skill.level

    def save(self, commit=True):
        profile = super().save(commit=False)

        if not commit:
            return profile

        self.user.first_name = self.cleaned_data["first_name"]
        self.user.last_name = self.cleaned_data["last_name"]
        self.user.save()

        profile.save()
        profile.interests.set(self.cleaned_data["interests"])

        for skill in Skill.objects.all():
            field_name = f"skill_{skill.id}"
            level = self.cleaned_data.get(field_name)

            if level is None:
                profile.studentskill_set.filter(skill=skill).delete()
            else:
                profile.studentskill_set.update_or_create(
                    skill=skill,
                    defaults={"level": level},
                )

        return profile


class StudentSignUpForm(UserCreationForm):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField(required=True)
    grade_level = forms.ChoiceField(
        choices=StudentProfile.GRADE_LEVELS
    )

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "grade_level",
            "password1",
            "password2",
        ]

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if not email.endswith("@utrgv.edu"):
            raise forms.ValidationError(
                    "Please use your UTRGV school email."
            )
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with this email already exists."
            )
        return email

    def save(self, commit=True):
        user = super().save(commit=False)

        user.first_name = self.cleaned_data["first_name"]
        user.last_name = self.cleaned_data["last_name"]
        user.email = self.cleaned_data["email"]

        if commit:
            user.save()

            StudentProfile.objects.create(
                user=user,
                grade_level=self.cleaned_data["grade_level"],
            )

        return user

class ClassForm(forms.ModelForm):
    class Meta:
        model = Class
        fields = ["name", "description"]
        widgets = {
            "name": forms.TextInput(attrs={
                "placeholder": "Example: CS 4390 - Senior Project",
            }),
            "description": forms.Textarea(attrs={
                "rows": 4,
                "placeholder": "Describe your class...",
            }),
        }

class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = [
            "title",
            "description",
            "interests",
            "class_group",
            "max_members",
        ]

        labels = {
            "title": "Project Title",
            "description": "Description",
            "interests": "Project Interests",
            "class_group": "Class (Optional)",
            "max_members": "Maximum Team Members",
        }

        widgets = {
            "title": forms.TextInput(attrs={
                "placeholder": "e.g. Campus Connect",
            }),
            "description": forms.Textarea(attrs={
                "rows": 3,
                "placeholder": "Describe your project and what you hope to accomplish...",
            }),
            "interests": forms.CheckboxSelectMultiple(),
        }


    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["class_group"].empty_label = (
            "Independent Project (No Class)"
        )
        class_group_query = (
            Q(members=user)
            if user is not None and user.is_authenticated
            else Q(pk__in=[])
        )
        if self.instance.pk and self.instance.class_group_id:
            class_group_query |= Q(pk=self.instance.class_group_id)
        self.fields["class_group"].queryset = Class.objects.filter(
            class_group_query
        )

        self.fields["max_members"].min_value = 2
        self.fields["max_members"].max_value = 10
        self.fields["max_members"].widget.attrs.update({
            "min": 2,
            "max": 10,
        })
        self.project_fields = [self[name] for name in self.Meta.fields]

        self.skills = list(Skill.objects.order_by("name"))
        existing_requirements = {
            requirement.skill_id: requirement
            for requirement in self.instance.skill_requirements.all()
        } if self.instance.pk else {}
        self.core_skill_rows = []
        self.supporting_skill_rows = []

        for skill in self.skills:
            requirement = existing_requirements.get(skill.pk)
            for category, rows, is_core in (
                ("core", self.core_skill_rows, True),
                ("supporting", self.supporting_skill_rows, False),
            ):
                checkbox_name = f"{category}_skill_{skill.pk}"
                level_name = f"{category}_level_{skill.pk}"
                self.fields[checkbox_name] = forms.BooleanField(
                    label=skill.name,
                    required=False,
                )
                self.fields[level_name] = forms.TypedChoiceField(
                    label="Minimum experience level",
                    choices=[("", "Select level"), *StudentSkill.LEVELS],
                    coerce=int,
                    empty_value=None,
                    required=False,
                )
                selected = bool(requirement and requirement.is_core == is_core)
                self.fields[checkbox_name].initial = selected
                self.fields[level_name].initial = (
                    requirement.min_level if selected else None
                )
                rows.append({
                    "name": skill.name,
                    "checkbox": self[checkbox_name],
                    "level": self[level_name],
                })

    def clean(self):
        cleaned_data = super().clean()
        for skill in self.skills:
            core_name = f"core_skill_{skill.pk}"
            supporting_name = f"supporting_skill_{skill.pk}"
            core_selected = cleaned_data.get(core_name, False)
            supporting_selected = cleaned_data.get(supporting_name, False)

            if core_selected and supporting_selected:
                self.add_error(
                    supporting_name,
                    "A skill cannot be both core and supporting.",
                )

            for category, selected in (
                ("core", core_selected),
                ("supporting", supporting_selected),
            ):
                level_name = f"{category}_level_{skill.pk}"
                if selected and cleaned_data.get(level_name) is None:
                    self.add_error(level_name, "Select a minimum experience level.")

        return cleaned_data

    def save_requirements(self, project):
        project.skill_requirements.all().delete()

        requirements = []

        for skill in self.skills:
            for category, is_core in (
                ("core", True),
                ("supporting", False),
            ):
                if not self.cleaned_data.get(
                    f"{category}_skill_{skill.pk}"
                ):
                    continue

                requirements.append(
                    ProjectSkillRequirement(
                        project=project,
                        skill=skill,
                        is_core=is_core,
                        min_level=self.cleaned_data[
                            f"{category}_level_{skill.pk}"
                        ],
                    )
                )

        ProjectSkillRequirement.objects.bulk_create(requirements)



class CalendarEventForm(forms.ModelForm):
    class Meta:
        model = CalendarEvent
        fields = ["title", "date", "description"]

        labels = {
            "title": "Event Title",
            "date": "Date",
            "description": "Description (Optional)",
        }

        widgets = {
            "title": forms.TextInput(
                attrs={"placeholder": "e.g. Project meeting"}
            ),
            "date": forms.DateInput(
                attrs={"type": "date"}
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 3,
                    "placeholder": "Add any important details..."
                }
            ),
        }

    def clean_date(self):
        event_date = self.cleaned_data["date"]

        if event_date < timezone.localdate():
            raise ValidationError(
                "Events cannot be scheduled in the past."
            )

        return event_date

class ProjectProgressUpdateForm(forms.ModelForm):
    class Meta:
        model = ProjectProgressUpdate

        fields = [
            "title",
            "description",
            "status",
        ]

        labels = {
            "title": "Update Title",
            "description": "Progress Description",
            "status": "Status",
        }

        widgets = {
            "title": forms.TextInput(attrs={
                "placeholder": "e.g. Complete dashboard redesign",
                "class": "progress-input",
            }),

            "description": forms.Textarea(attrs={
                "rows": 5,
                "placeholder": (
                    "Describe what you've accomplished, "
                    "what you're working on, or any challenges..."
                ),
                "class": "progress-input",
            }),

            "status": forms.Select(attrs={
                "class": "progress-input",
            }),
        }