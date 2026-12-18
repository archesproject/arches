import type { CardXNodeXWidgetData } from "@/arches_vue_components/types.ts";
import type { ReferenceSelectDatatypeCardXNodeXWidgetData } from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

export interface ReferenceCheckboxCardXNodeXWidgetData
    extends CardXNodeXWidgetData {
    config: CardXNodeXWidgetData["config"] & {
        labelValueType?: string;
    };
    node: ReferenceSelectDatatypeCardXNodeXWidgetData["node"];
}
