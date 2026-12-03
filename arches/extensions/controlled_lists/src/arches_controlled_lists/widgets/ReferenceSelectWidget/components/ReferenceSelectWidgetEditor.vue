<script setup lang="ts">
import { computed, ref, watch, watchEffect } from "vue";

import { useGettext } from "vue3-gettext";
import TreeSelect from "openvue/treeselect";

import { useReferenceSelectOptionsStore } from "@/arches_controlled_lists/stores/useReferenceSelectOptionsStore.ts";
import { buildReferenceSelectAliasedNodeData } from "@/arches_controlled_lists/datatypes/reference-select/utils.ts";

import type { Ref } from "vue";
import type { TreeExpandedKeys, TreeFilterEvent } from "openvue/tree";
import type { TreeNode } from "openvue/treenode";

import type { ReferenceSelectAliasedNodeData } from "@/arches_controlled_lists/datatypes/reference-select/types.ts";
import type {
    ReferenceSelectDatatypeCardXNodeXWidgetData,
    ReferenceSelectDetails,
    ReferenceSelectTreeNode,
    ReferenceSelectNodeValue,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

const {
    aliasedNodeData,
    cardXNodeXWidgetData,
    graphSlug,
    nodeAlias,
    systemLanguageCode,
} = defineProps<{
    aliasedNodeData?: ReferenceSelectAliasedNodeData | null;
    cardXNodeXWidgetData?: ReferenceSelectDatatypeCardXNodeXWidgetData;
    graphSlug?: string;
    nodeAlias?: string;
    systemLanguageCode: string;
}>();

const emit = defineEmits<{
    (event: "update:isLoading", isLoading: boolean): void;
    (
        event: "update:aliasedNodeData",
        updatedValue: ReferenceSelectAliasedNodeData,
    ): void;
    (event: "ready"): void;
}>();

const { current: preferredLanguageCode } = useGettext();

const referenceSelectOptionsStore = useReferenceSelectOptionsStore();

const options = ref<ReferenceSelectTreeNode[]>();
const isLoading = ref(false);
const optionsLoaded = ref(false);
const optionsError = ref<string | null>(null);
const expandedKeys: Ref<TreeExpandedKeys> = ref({});
const preFilterExpandedKeys: Ref<TreeExpandedKeys | null> = ref(null);

const initialValueFromTileData = computed(() => {
    if (!aliasedNodeData?.node_value?.length) {
        return undefined;
    }
    return aliasedNodeData.node_value.reduce<Record<string, boolean>>(
        (accumulator, item) => {
            const listItemId = item.labels?.[0]?.list_item_id;
            if (listItemId) {
                accumulator[listItemId] = true;
            }
            return accumulator;
        },
        {},
    );
});

watchEffect(() => {
    getOptions();
});

watch(isLoading, (newValue) => {
    emit("update:isLoading", newValue);
});

function optionAsNode(item: ReferenceSelectTreeNode): ReferenceSelectTreeNode {
    return {
        key: item.list_item_id,
        label: item.display_value,
        children: item.children?.map(optionAsNode),
        data: item as unknown as ReferenceSelectDetails,
    };
}

function optionsAsNodes(
    items: ReferenceSelectTreeNode[],
): ReferenceSelectTreeNode[] {
    return items.map(optionAsNode);
}

// Branches start collapsed so large lists open quickly. While filtering,
// expand branches whose own label doesn't match (i.e. that are only shown
// because of a matching descendant) so the matches are visible.
function collectKeysToRevealMatches(
    filteredNodes: TreeNode[],
    filterText: string,
    keysToExpand: TreeExpandedKeys,
): void {
    for (const node of filteredNodes) {
        if (!node.children?.length) {
            continue;
        }
        const label = String(node.label ?? "").toLocaleLowerCase();
        if (label.includes(filterText)) {
            continue;
        }
        keysToExpand[node.key] = true;
        collectKeysToRevealMatches(node.children, filterText, keysToExpand);
    }
}

function onFilter(event: TreeFilterEvent): void {
    const filterText = event.value.trim().toLocaleLowerCase();
    if (!filterText) {
        restorePreFilterExpandedKeys();
        return;
    }
    if (preFilterExpandedKeys.value === null) {
        preFilterExpandedKeys.value = expandedKeys.value;
    }
    const keysToExpand: TreeExpandedKeys = {};
    collectKeysToRevealMatches(event.filteredNodes, filterText, keysToExpand);
    expandedKeys.value = { ...preFilterExpandedKeys.value, ...keysToExpand };
}

function restorePreFilterExpandedKeys(): void {
    if (preFilterExpandedKeys.value !== null) {
        expandedKeys.value = preFilterExpandedKeys.value;
        preFilterExpandedKeys.value = null;
    }
}

async function getOptions() {
    try {
        if (optionsLoaded.value) {
            return;
        }
        if (!graphSlug || !nodeAlias) {
            return;
        }

        isLoading.value = true;

        const widgetOptions =
            await referenceSelectOptionsStore.fetchWidgetOptions(
                graphSlug,
                nodeAlias,
            );

        options.value = optionsAsNodes(widgetOptions);
    } catch (error) {
        optionsError.value = (error as Error).message;
    } finally {
        isLoading.value = false;
        if (!optionsLoaded.value) {
            emit("ready");
        }
        optionsLoaded.value = true;
    }
}

function onUpdateModelValue(
    updatedValue: { [key: string]: boolean } | null,
): void {
    if (!updatedValue) {
        emit(
            "update:aliasedNodeData",
            buildReferenceSelectAliasedNodeData(
                null,
                preferredLanguageCode,
                systemLanguageCode,
            ),
        );
        return;
    }

    const nodeValue: ReferenceSelectNodeValue[] = [];

    for (const updatedListItemId of Object.keys(updatedValue)) {
        const optionsQueue = [...(options.value || [])];
        let selectedOption: ReferenceSelectTreeNode | undefined;

        for (const option of optionsQueue) {
            if (option.key === updatedListItemId) {
                selectedOption = option;
                break;
            }

            if (option.children) {
                optionsQueue.push(...option.children);
            }
        }

        const listId = selectedOption?.data.list_item_values.find(
            (item) => item.list_item_id === updatedListItemId,
        )?.id;

        nodeValue.push({
            list_id: listId!,
            labels: selectedOption!.data.list_item_values,
            uri: selectedOption!.data.uri,
        });
    }

    emit(
        "update:aliasedNodeData",
        buildReferenceSelectAliasedNodeData(
            nodeValue,
            preferredLanguageCode,
            systemLanguageCode,
        ),
    );
}
</script>

<template>
    <TreeSelect
        v-model:expanded-keys="expandedKeys"
        style="display: flex"
        option-value="list_item_id"
        :input-id="nodeAlias"
        :fluid="true"
        :loading="isLoading"
        :options="options"
        :filter="true"
        :filter-placeholder="$gettext('Search')"
        :model-value="initialValueFromTileData"
        :placeholder="cardXNodeXWidgetData?.config.placeholder"
        :selection-mode="
            cardXNodeXWidgetData?.node.config.multiValue ? 'multiple' : 'single'
        "
        :show-clear="true"
        @filter="onFilter"
        @hide="restorePreFilterExpandedKeys"
        @update:model-value="onUpdateModelValue($event)"
    />
</template>
