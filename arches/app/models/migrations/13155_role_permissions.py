import logging
from django.db import migrations

logger = logging.getLogger(__name__)

# Each role permission is granted to the default group that used to be checked
# by name, so upgraded instances keep the same access.
ROLE_PERMISSIONS = {
    ("resourceinstance", "edit_resources"): (
        "Can use the resource editor",
        "Resource Editor",
    ),
    ("resourceinstance", "export_resources"): (
        "Can export search results",
        "Resource Exporter",
    ),
    ("spatialview", "manage_application"): (
        "Can administer map layers, spatial views and user preferences",
        "Application Administrator",
    ),
    ("graphmodel", "manage_graphs"): (
        "Can use the Arches Designer",
        "Graph Editor",
    ),
    ("concept", "manage_rdm"): (
        "Can manage the Reference Data Manager and controlled lists",
        "RDM Administrator",
    ),
    ("resourceinstance", "edit_system_settings"): (
        "Can edit system settings",
        "System Administrator",
    ),
    ("resourceinstance", "review_resources"): (
        "Can review provisional edits",
        "Resource Reviewer",
    ),
}


def grant_role_permissions(apps, schema_editor):
    ContentType = apps.get_model("contenttypes", "ContentType")
    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")

    for (model, codename), (name, group_name) in ROLE_PERMISSIONS.items():
        # post_migrate creates permissions only after every migration has run.
        content_type, _ = ContentType.objects.get_or_create(
            app_label="models", model=model
        )
        permission, _ = Permission.objects.get_or_create(
            codename=codename,
            content_type=content_type,
            defaults={"name": name},
        )
        group = Group.objects.filter(name=group_name).first()
        if group is None:
            logger.warning(
                "Group %r not found, %s was not granted", group_name, codename
            )
            continue
        permission.group_set.add(group)


def remove_role_permissions(apps, schema_editor):
    Permission = apps.get_model("auth", "Permission")
    for model, codename in ROLE_PERMISSIONS:
        Permission.objects.filter(
            codename=codename,
            content_type__app_label="models",
            content_type__model=model,
        ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("models", "13064_reference_datatype_relational_views"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="resourceinstance",
            options={
                "managed": True,
                "permissions": (
                    ("no_access_to_resourceinstance", "No Access"),
                    ("edit_resources", "Can use the resource editor"),
                    ("export_resources", "Can export search results"),
                    ("edit_system_settings", "Can edit system settings"),
                    ("review_resources", "Can review provisional edits"),
                ),
            },
        ),
        migrations.AlterModelOptions(
            name="spatialview",
            options={
                "managed": True,
                "permissions": (
                    (
                        "manage_application",
                        "Can administer map layers, spatial views and user preferences",
                    ),
                ),
            },
        ),
        migrations.AlterModelOptions(
            name="graphmodel",
            options={
                "managed": True,
                "permissions": (("manage_graphs", "Can use the Arches Designer"),),
            },
        ),
        migrations.AlterModelOptions(
            name="concept",
            options={
                "managed": True,
                "permissions": (
                    (
                        "manage_rdm",
                        "Can manage the Reference Data Manager and controlled lists",
                    ),
                ),
            },
        ),
        migrations.RunPython(grant_role_permissions, remove_role_permissions),
    ]
