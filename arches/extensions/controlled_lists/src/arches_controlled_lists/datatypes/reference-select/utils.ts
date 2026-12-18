import {
    ALT_LABEL,
    NOTE_CHOICES,
    PREF_LABEL,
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

const NOTE_ORDER: string[] = Object.values(NOTE_CHOICES);

export function buildReferenceSelectAliasedNodeData(
    nodeValue: ReferenceSelectNodeValue[] | null,
    preferredLanguageCode: string,
    systemLanguageCode: string,
): ReferenceSelectAliasedNodeData {
    const details: ReferenceSelectDetails[] = nodeValue
        ? nodeValue.map((item) => ({
              children: [],
              guide: false,
              note_values: [],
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

function languageWithoutRegion(languageCode: string): string {
    return languageCode.split(/[-_]/)[0].toLowerCase();
}

/**
 * Builds the display value from each reference's preferred label in the
 * given language, or returns null when any reference has none. Those are
 * the labels the server picks too, whatever its fallback language, so
 * the result matches a fresh `display_value` in that language.
 */
export function buildPreferredLanguageDisplayValue(
    nodeValue: ReferenceSelectNodeValue[],
    preferredLanguageCode: string,
): string | null {
    const preferredLanguage = languageWithoutRegion(preferredLanguageCode);
    const labels = nodeValue.map((item) =>
        getItemLabel(item, preferredLanguageCode, preferredLanguageCode),
    );
    const hasPreferredLabelForEveryItem = labels.every(
        (label) =>
            label.valuetype_id === PREF_LABEL &&
            languageWithoutRegion(label.language_id) === preferredLanguage,
    );
    if (!hasPreferredLabelForEveryItem) {
        return null;
    }
    return labels.map((label) => label.value).join(", ");
}

export function matchesLanguage(
    languageId: string,
    languageCode: string,
): boolean {
    return (
        languageWithoutRegion(languageId) ===
        languageWithoutRegion(languageCode)
    );
}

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
            labels: node.data.list_item_values,
            searchText: node.data.list_item_values
                .map((label) => label.value)
                .join(" "),
        },
        ...flattenBrowseOptions(
            node.children,
            depth + 1,
            [...path, node.label],
            node.key,
        ),
    ]);
}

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
            (first, second) =>
                NOTE_ORDER.indexOf(first.valuetype_id) -
                NOTE_ORDER.indexOf(second.valuetype_id),
        );
}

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

export function isLocalListItemUri(uri: string): boolean {
    return uri.includes("/plugins/controlled-list-manager/item/");
}
