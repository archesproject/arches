from django.db import migrations

REFERENCE_SELECT_WIDGET_ID = "19e56148-82b8-47eb-b66e-f6243639a1a8"


class Migration(migrations.Migration):
    """Adds the `showBrowseList` setting to the reference select widget's
    default config, so new reference widgets show the "Browse List" button.
    Existing widgets keep their config; a missing setting also means shown."""

    dependencies = [
        ("arches_controlled_lists", "0013_hash_listitemvalue_unique_constraint"),
    ]

    operations = [
        migrations.RunSQL(
            f"""
            UPDATE widgets
            SET defaultconfig = defaultconfig || '{{"showBrowseList": true}}'::jsonb
            WHERE widgetid = '{REFERENCE_SELECT_WIDGET_ID}';
            """,
            f"""
            UPDATE widgets
            SET defaultconfig = defaultconfig - 'showBrowseList'
            WHERE widgetid = '{REFERENCE_SELECT_WIDGET_ID}';
            """,
        ),
    ]
