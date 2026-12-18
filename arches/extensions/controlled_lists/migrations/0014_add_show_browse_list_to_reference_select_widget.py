from django.db import migrations

REFERENCE_SELECT_WIDGET_ID = "19e56148-82b8-47eb-b66e-f6243639a1a8"


def _update_published_graphs(apps, graph_transformer):
    PublishedGraph = apps.get_model("models", "PublishedGraph")
    batch_size = 25
    graphs_to_update = []

    queryset = PublishedGraph.objects.exclude(serialized_graph__isnull=True)
    for published_graph in queryset.iterator(chunk_size=batch_size):
        if graph_transformer(published_graph.serialized_graph):
            graphs_to_update.append(published_graph)
            if len(graphs_to_update) == batch_size:
                PublishedGraph.objects.bulk_update(
                    graphs_to_update, ["serialized_graph"]
                )
                graphs_to_update = []

    if graphs_to_update:
        PublishedGraph.objects.bulk_update(graphs_to_update, ["serialized_graph"])


def _add_show_browse_list(serialized_graph):
    changed = False
    for widget in serialized_graph.get("cards_x_nodes_x_widgets", []):
        if widget.get("widget_id") == REFERENCE_SELECT_WIDGET_ID:
            widget["config"] = {**(widget.get("config") or {}), "showBrowseList": True}
            changed = True
    return changed


def _remove_show_browse_list(serialized_graph):
    changed = False
    for widget in serialized_graph.get("cards_x_nodes_x_widgets", []):
        config = widget.get("config") or {}
        if (
            widget.get("widget_id") == REFERENCE_SELECT_WIDGET_ID
            and "showBrowseList" in config
        ):
            del config["showBrowseList"]
            changed = True
    return changed


class Migration(migrations.Migration):
    dependencies = [
        ("arches_controlled_lists", "0013_hash_listitemvalue_unique_constraint"),
    ]

    def update_published_graphs(apps, schema_editor):
        _update_published_graphs(apps, _add_show_browse_list)

    def reverse_published_graphs(apps, schema_editor):
        _update_published_graphs(apps, _remove_show_browse_list)

    operations = [
        migrations.RunSQL(
            f"""
            UPDATE widgets
            SET defaultconfig = defaultconfig || '{{"showBrowseList": true}}'::jsonb
            WHERE widgetid = '{REFERENCE_SELECT_WIDGET_ID}';

            UPDATE cards_x_nodes_x_widgets
            SET config = config || '{{"showBrowseList": true}}'::jsonb
            WHERE widgetid = '{REFERENCE_SELECT_WIDGET_ID}';
            """,
            f"""
            UPDATE widgets
            SET defaultconfig = defaultconfig - 'showBrowseList'
            WHERE widgetid = '{REFERENCE_SELECT_WIDGET_ID}';

            UPDATE cards_x_nodes_x_widgets
            SET config = config - 'showBrowseList'
            WHERE widgetid = '{REFERENCE_SELECT_WIDGET_ID}';
            """,
        ),
        migrations.RunPython(update_published_graphs, reverse_published_graphs),
    ]
