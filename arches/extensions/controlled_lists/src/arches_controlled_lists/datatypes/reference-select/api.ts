import { generateArchesURL } from "@/arches_vue_components/application/generate-arches-url.ts";

import { fetchListItemAncestorPath } from "@/arches_controlled_lists/api.ts";

import type { ControlledListItem } from "@/arches_controlled_lists/types.ts";
import type {
    ReferenceSelectItemDetails,
    ReferenceSelectTreeNode,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

export async function fetchControlledListOptions(
    graphSlug: string,
    nodeAlias: string,
    languageCode?: string,
    includeNotes = false,
): Promise<ReferenceSelectTreeNode[]> {
    const queryParameters: Record<string, string> = {
        graph_slug: graphSlug,
        node_alias: nodeAlias,
    };
    if (includeNotes) {
        queryParameters.include_notes = "true";
    }
    const response = await fetch(
        generateArchesURL(
            "arches:controlled_list_options",
            {},
            queryParameters,
            languageCode,
        ),
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
}

export async function fetchReferenceSelectItemDetails(
    itemId: string,
): Promise<ReferenceSelectItemDetails> {
    const parsed = await fetchListItemAncestorPath(itemId);
    const [list, ...items] = parsed.paths[0].searchResults as [
        { id: string; name: string },
        ...ControlledListItem[],
    ];
    return {
        listId: list.id,
        listName: list.name,
        ancestors: items.slice(0, -1),
        item: items[items.length - 1],
    };
}
