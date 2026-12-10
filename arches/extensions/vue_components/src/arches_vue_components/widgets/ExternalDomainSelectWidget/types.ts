import type { BaseWidgetProps } from "@/arches_vue_components/widgets/types.ts";
import type { CardXNodeXWidgetData } from "@/arches_vue_components/types.ts";
import type {
    ExternalDomainAliasedNodeData,
    ExternalDomainOptionId,
} from "@/arches_vue_components/datatypes/external-domain/types.ts";

export interface ExternalDomainSelectWidgetProps extends BaseWidgetProps {
    cardXNodeXWidgetData?: CardXNodeXWidgetData;
    aliasedNodeData?: ExternalDomainAliasedNodeData | null;
    value?: ExternalDomainOptionId | null;
}
