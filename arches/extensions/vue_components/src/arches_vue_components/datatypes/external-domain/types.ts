import type { AliasedNodeData } from "@/arches_vue_components/types.ts";

export type ExternalDomainOptionId = string | number;

export interface ExternalDomainOption {
    id: ExternalDomainOptionId;
    text: string;
}

export interface ExternalDomainAliasedNodeData extends AliasedNodeData {
    node_value: ExternalDomainOptionId | null;
    details: never[];
}
