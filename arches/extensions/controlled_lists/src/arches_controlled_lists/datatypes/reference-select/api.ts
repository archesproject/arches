import { generateArchesURL } from "@/arches_vue_components/application/generate-arches-url.ts";

import type { ReferenceSelectTreeNode } from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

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
