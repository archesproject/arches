import {
    ALT_LABEL,
    NOTE_CHOICES,
} from "@/arches_controlled_lists/constants.ts";
import { getItemLabel } from "@/arches_controlled_lists/utils.ts";

import type {
    ControlledListItem,
    ControlledListItemImage,
    Value,
} from "@/arches_controlled_lists/types.ts";
import type {
    ReferenceSelectAliasedNodeData,
    ReferenceSelectBrowseOption,
    ReferenceSelectNodeValue,
    ReferenceSelectDetails,
    ReferenceSelectTreeNode,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

export function buildReferenceSelectAliasedNodeData(
    nodeValue: ReferenceSelectNodeValue[] | null,
    preferredLanguageCode: string,
    systemLanguageCode: string,
): ReferenceSelectAliasedNodeData {
    const details: ReferenceSelectDetails[] = nodeValue
        ? nodeValue.map((item) => ({
              children: [],
              display_value: getItemLabel(
                  item,
                  preferredLanguageCode,
                  systemLanguageCode,
              ).value,
              list_item_id: item.labels[0]?.list_item_id ?? "",
              list_item_values: item.labels,
              sortorder: 0,
              uri: item.uri,
          }))
        : [];
    return {
        node_value: nodeValue,
        display_value:
            nodeValue
                ?.map(
                    (item) =>
                        getItemLabel(
                            item,
                            preferredLanguageCode,
                            systemLanguageCode,
                        ).value,
                )
                .filter(Boolean)
                .join(", ") ?? "",
        details: details,
    };
}

// ── Browse List drawer helpers ─────────────────────────────────────────────

// True when a value's language is the given language, ignoring region and
// capitalization ("en-US" matches "en").
export function matchesLanguage(
    languageId: string | null | undefined,
    languageCode: string,
): boolean {
    if (!languageId || !languageCode) {
        return false;
    }
    const base = (code: string) => code.split(/[-_]/)[0].toLowerCase();
    return base(languageId) === base(languageCode);
}

// Flattens the widget's option tree into display order, keeping each item's
// depth and the labels of its ancestors.
export function flattenBrowseOptions(
    nodes: ReferenceSelectTreeNode[],
    depth = 0,
    path: string[] = [],
    parentId: string | null = null,
): ReferenceSelectBrowseOption[] {
    return nodes.flatMap((node) => [
        {
            id: node.key,
            label: node.label,
            depth,
            path,
            parentId,
            searchText: (node.data?.list_item_values ?? [])
                .map((label) => label.value)
                .join(" "),
        },
        ...flattenBrowseOptions(
            node.children ?? [],
            depth + 1,
            [...path, node.label],
            node.key,
        ),
    ]);
}

const NOTE_ORDER: string[] = Object.values(NOTE_CHOICES);

// Notes (scope note, definition, …) in the given language only, in the order
// the Controlled List Manager lists note types.
export function getItemNotes(
    item: ControlledListItem,
    languageCode: string,
): Value[] {
    return item.values
        .filter(
            (value) =>
                NOTE_ORDER.includes(value.valuetype_id) &&
                matchesLanguage(value.language_id, languageCode),
        )
        .sort(
            (a, b) =>
                NOTE_ORDER.indexOf(a.valuetype_id) -
                NOTE_ORDER.indexOf(b.valuetype_id),
        );
}

// Alternate labels in the given language. Hidden labels are not shown.
export function getItemAltLabels(
    item: ControlledListItem,
    languageCode: string,
): Value[] {
    return item.values.filter(
        (value) =>
            value.valuetype_id === ALT_LABEL &&
            matchesLanguage(value.language_id, languageCode),
    );
}

// One image metadata value (title, alt text, …) in the given language.
export function getImageMetadata(
    image: ControlledListItemImage,
    metadataType: string,
    languageCode: string,
): string {
    return (
        image.metadata.find(
            (metadatum) =>
                metadatum.metadata_type === metadataType &&
                matchesLanguage(metadatum.language_id, languageCode),
        )?.value ?? ""
    );
}

// URIs the Controlled List Manager generates for items that have no external
// identifier.
export function isLocalListItemUri(uri: string): boolean {
    return uri.includes("/plugins/controlled-list-manager/item/");
}
