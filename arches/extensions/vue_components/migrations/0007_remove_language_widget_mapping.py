from django.db import migrations

EXTERNAL_DOMAIN_SELECT_WIDGET_COMPONENT = "arches_vue_components/widgets/ExternalDomainSelectWidget/ExternalDomainSelectWidget.vue"
LANGUAGE_SELECT_WIDGET_COMPONENT = (
    "arches_vue_components/widgets/LanguageSelectWidget/LanguageSelectWidget.vue"
)


def remove_language_widget_mapping(apps, schema_editor):
    WidgetMapping = apps.get_model("arches_vue_components", "WidgetMapping")
    WidgetMapping.objects.filter(
        widget__name="language-widget", component=LANGUAGE_SELECT_WIDGET_COMPONENT
    ).delete()


def restore_language_widget_mapping(apps, schema_editor):
    # LanguageSelectWidget no longer exists, so restore to the generic widget.
    Widget = apps.get_model("models", "Widget")
    WidgetMapping = apps.get_model("arches_vue_components", "WidgetMapping")
    widget = Widget.objects.filter(name="language-widget").first()
    if widget:
        WidgetMapping.objects.update_or_create(
            widget=widget,
            defaults={"component": EXTERNAL_DOMAIN_SELECT_WIDGET_COMPONENT},
        )


class Migration(migrations.Migration):

    dependencies = [
        ("arches_vue_components", "0006_add_language_widget_mapping"),
    ]

    operations = [
        migrations.RunPython(
            remove_language_widget_mapping, restore_language_widget_mapping
        ),
    ]
