from django.db import migrations

# Blank widget defaults that 12587_move_default_value_to_node_config copied to nodes.
# On a node they mean no default, and some fail datatype validation (a blank date),
# which makes Graph.save() raise.
EMPTY_DEFAULT_VALUES = ("", [], {})


def _remove_empty_default_values(serialized_graph):
    changed = False
    for node in serialized_graph.get("nodes", []):
        config = node.get("config") or {}
        if "defaultValue" in config and config["defaultValue"] in EMPTY_DEFAULT_VALUES:
            del config["defaultValue"]
            changed = True
    return changed


def remove_empty_node_default_values(apps, schema_editor):
    schema_editor.execute("""
        UPDATE nodes
        SET config = config - 'defaultValue'
        WHERE config->'defaultValue' IN ('""'::jsonb, '[]'::jsonb, '{}'::jsonb);
    """)

    PublishedGraph = apps.get_model("models", "PublishedGraph")
    batch_size = 25
    graphs_to_update = []
    published_graphs = PublishedGraph.objects.exclude(serialized_graph__isnull=True)
    for published_graph in published_graphs.iterator(chunk_size=batch_size):
        if _remove_empty_default_values(published_graph.serialized_graph):
            graphs_to_update.append(published_graph)
            if len(graphs_to_update) == batch_size:
                PublishedGraph.objects.bulk_update(
                    graphs_to_update, ["serialized_graph"]
                )
                graphs_to_update = []
    if graphs_to_update:
        PublishedGraph.objects.bulk_update(graphs_to_update, ["serialized_graph"])


class Migration(migrations.Migration):

    dependencies = [
        ("models", "13155_role_permissions"),
    ]

    operations = [
        migrations.RunPython(
            remove_empty_node_default_values, migrations.RunPython.noop
        ),
    ]
