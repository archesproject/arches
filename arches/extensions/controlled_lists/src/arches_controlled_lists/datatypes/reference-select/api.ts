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
): Promise<ReferenceSelectTreeNode[]> {
    const response = await fetch(
        generateArchesURL(
            "arches:controlled_list_options",
            {},
            { graph_slug: graphSlug, node_alias: nodeAlias },
            languageCode,
        ),
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
}

// Uses the list item path endpoint, which returns the list followed by each
// item from the top of the hierarchy down to the requested one.
export async function fetchReferenceSelectItemDetails(
    itemId: string,
): Promise<ReferenceSelectItemDetails> {
    const parsed = await fetchListItemAncestorPath(itemId);
    const [list, ...items] = parsed.paths[0].searchResults as [
        { id: string; name: string },
        ...ControlledListItem[],
    ];
    const item = items.pop();
    if (!item) {
        throw new Error(`List item ${itemId} not found`);
    }
    return {
        listId: list.id,
        listName: list.name,
        ancestors: items,
        item,
    };
}
