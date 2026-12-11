import { PREF_LABEL } from "@/arches_controlled_lists/constants.ts";
import { getItemLabel } from "@/arches_controlled_lists/utils.ts";

import type {
    ReferenceSelectAliasedNodeData,
    ReferenceSelectNodeValue,
    ReferenceSelectDetails,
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
