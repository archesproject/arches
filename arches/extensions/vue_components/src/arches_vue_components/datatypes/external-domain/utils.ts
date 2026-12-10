import type {
    ExternalDomainAliasedNodeData,
    ExternalDomainOption,
    ExternalDomainOptionId,
} from "@/arches_vue_components/datatypes/external-domain/types.ts";

export function findExternalDomainOption(
    nodeValue: ExternalDomainOptionId | null,
    options: ExternalDomainOption[],
): ExternalDomainOption | undefined {
    if (nodeValue === null || nodeValue === undefined) {
        return undefined;
    }
    // Ids may be numeric (e.g. auth_user pk) while tile data may hold strings.
    return options.find((option) => String(option.id) === String(nodeValue));
}

export function buildExternalDomainAliasedNodeData(
    nodeValue: ExternalDomainOptionId | null,
    options: ExternalDomainOption[],
): ExternalDomainAliasedNodeData {
    const option = findExternalDomainOption(nodeValue, options);
    return {
        node_value: nodeValue,
        display_value:
            option?.text ?? (nodeValue === null ? "" : String(nodeValue)),
        details: [],
    };
}
