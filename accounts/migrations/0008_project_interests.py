from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0007_alter_interest_id_alter_project_id_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="project",
            name="interests",
            field=models.ManyToManyField(
                blank=True,
                related_name="projects",
                to="accounts.interest",
            ),
        ),
    ]
