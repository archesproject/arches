import type { TreeNode } from "openvue/treenode";

import type {
    AliasedNodeData,
    CardXNodeXWidgetData,
} from "@/arches_vue_components/types.ts";
import type { ControlledListItem } from "@/arches_controlled_lists/types.ts";

export interface ReferenceSelectDatatypeCardXNodeXWidgetData
    extends CardXNodeXWidgetData {
    config: CardXNodeXWidgetData["config"] & {
        // Shows the "Browse List" button. Missing means true.
        showBrowseList?: boolean;
    };
    node: CardXNodeXWidgetData["node"] & {
        config: {
            controlledList: string;
            multiValue: boolean;
        };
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
    list_item_id: string;
    list_item_values: ReferenceSelectLabel[];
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

// One list item as shown by the Browse List drawer: the item itself (labels,
// notes, images), its ancestors from the top of the list down, and the list.
export interface ReferenceSelectItemDetails {
    listId: string;
    listName: string;
    ancestors: ControlledListItem[];
    item: ControlledListItem;
}

// A row in the Browse List drawer's dropdown: the widget's option tree,
// flattened in display order.
export interface ReferenceSelectBrowseOption {
    id: string;
    label: string;
    depth: number;
    path: string[];
    parentId: string | null;
    // Every label of the item, joined, so the dropdown filter also matches
    // alternate and other-language labels.
    searchText: string;
}

export interface ReferenceSelectAliasedNodeData extends AliasedNodeData {
    node_value: ReferenceSelectNodeValue[] | null;
    details: ReferenceSelectDetails[];
}
