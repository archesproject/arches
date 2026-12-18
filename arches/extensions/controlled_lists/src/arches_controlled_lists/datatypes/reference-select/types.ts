import type { TreeNode } from "openvue/treenode";

import type {
    AliasedNodeData,
    CardXNodeXWidgetData,
} from "@/arches_vue_components/types.ts";
import type { ControlledListItem } from "@/arches_controlled_lists/types.ts";

export interface ReferenceSelectDatatypeCardXNodeXWidgetData
    extends CardXNodeXWidgetData {
    config: CardXNodeXWidgetData["config"] & {
        showBrowseList?: boolean;
    };
    node: CardXNodeXWidgetData["node"] & {
        config: {
            controlledList: string;
            multiValue: boolean;
        };
    };
}

export interface ReferenceCheckboxDatatypeCardXNodeXWidgetData
    extends ReferenceSelectDatatypeCardXNodeXWidgetData {
    config: CardXNodeXWidgetData["config"] & {
        labelValueType?: string;
    };
}

export type ReferenceSelectValue = ReferenceSelectNodeValue[];

export interface ReferenceSelectNodeValue {
    list_id: string;
    uri: string;
    labels: ReferenceSelectLabel[];
}

export interface ReferenceSelectDetails {
    children: ReferenceSelectNodeValue[];
    display_value: string;
    guide?: boolean;
    list_item_id: string;
    list_item_values: ReferenceSelectLabel[];
    note_values?: ReferenceSelectLabel[];
    sortorder: number;
    uri: string;
}

export interface ReferenceSelectLabel {
    id: string;
    language_id: string;
    list_item_id: string;
    value: string;
    valuetype_id: string;
}

export interface ReferenceSelectTreeNode extends TreeNode {
    key: string;
    label: string;
    children: ReferenceSelectTreeNode[];
    data: ReferenceSelectDetails;
}

export interface ReferenceSelectItemDetails {
    listId: string;
    listName: string;
    ancestors: ControlledListItem[];
    item: ControlledListItem;
}

export interface ReferenceSelectBrowseOption {
    id: string;
    label: string;
    depth: number;
    path: string[];
    parentId: string | null;
    labels: ReferenceSelectLabel[];
    searchText: string;
}

export interface ReferenceSelectSelectedValue {
    id: string;
    label: string;
}

export interface ReferenceSelectAliasedNodeData extends AliasedNodeData {
    node_value: ReferenceSelectNodeValue[] | null;
    details: ReferenceSelectDetails[];
}
