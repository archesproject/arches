<script setup lang="ts">
import { computed, ref, watch, watchEffect } from "vue";

import { useGettext } from "vue3-gettext";
import Button from "openvue/button";
import TreeSelect from "openvue/treeselect";

import ReferenceSelectBrowseDrawer from "@/arches_controlled_lists/widgets/ReferenceSelectWidget/components/ReferenceSelectWidgetEditor/components/ReferenceSelectBrowseDrawer.vue";

import { useReferenceSelectOptionsStore } from "@/arches_controlled_lists/stores/useReferenceSelectOptionsStore.ts";
import { buildReferenceSelectAliasedNodeData } from "@/arches_controlled_lists/datatypes/reference-select/utils.ts";
import { getItemLabel } from "@/arches_controlled_lists/utils.ts";

import type { Ref } from "vue";
import type { TreeExpandedKeys } from "openvue/tree";

import type { BrowseDrawerSelectedValue } from "@/arches_controlled_lists/widgets/ReferenceSelectWidget/components/ReferenceSelectWidgetEditor/components/ReferenceSelectBrowseDrawer.vue";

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

const { $gettext, current: preferredLanguageCode } = useGettext();

const referenceSelectOptionsStore = useReferenceSelectOptionsStore();

const options = ref<ReferenceSelectTreeNode[]>();
const isLoading = ref(false);
const optionsLoaded = ref(false);
const optionsError = ref<string | null>(null);
const expandedKeys: Ref<TreeExpandedKeys> = ref({});
const shouldShowBrowseDrawer = ref(false);

// Graph designers can hide the button per field; a missing setting means shown.
const showBrowseList = computed(
    () => cardXNodeXWidgetData?.config.showBrowseList !== false,
);
const isMultiValue = computed(
    () => !!cardXNodeXWidgetData?.node.config.multiValue,
);

// The values in the field, in field order, for the Browse List drawer.
const selectedValues = computed<BrowseDrawerSelectedValue[]>(() =>
    (aliasedNodeData?.node_value ?? []).map((item) => ({
        id: item.labels?.[0]?.list_item_id ?? "",
        label: getItemLabel(item, preferredLanguageCode, systemLanguageCode)
            .value,
    })),
);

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
    expandedKeys.value = {
        ...expandedKeys.value,
        [item.list_item_id]: true,
    };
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
    if (items.length > 0) {
        return items.map(optionAsNode);
    }
    return [];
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
        // A stored value whose item is no longer in the list has no option
        // to rebuild it from, so keep the stored value as it is.
        const storedValue = aliasedNodeData?.node_value?.find(
            (item) => item.labels?.[0]?.list_item_id === updatedListItemId,
        );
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

        if (!selectedOption) {
            if (storedValue) {
                nodeValue.push(storedValue);
            }
            continue;
        }

        const listId = selectedOption.data.list_item_values.find(
            (item) => item.list_item_id === updatedListItemId,
        )?.id;

        nodeValue.push({
            list_id: listId!,
            labels: selectedOption.data.list_item_values,
            uri: selectedOption.data.uri,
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

// Browse List drawer actions. Values keep their order: additions go last.
function useListItem(listItemId: string): void {
    onUpdateModelValue({ [listItemId]: true });
}

function addListItem(listItemId: string): void {
    onUpdateModelValue({
        ...(initialValueFromTileData.value ?? {}),
        [listItemId]: true,
    });
}

function removeListItem(listItemId: string): void {
    const remaining = { ...(initialValueFromTileData.value ?? {}) };
    delete remaining[listItemId];
    onUpdateModelValue(Object.keys(remaining).length ? remaining : null);
}
</script>

<template>
    <div class="field-with-button">
        <TreeSelect
            class="flex-input"
            style="display: flex"
            option-value="list_item_id"
            :input-id="nodeAlias"
            :fluid="true"
            :filter="true"
            :filter-placeholder="$gettext('Search list items...')"
            :loading="isLoading"
            :options="options"
            :expanded-keys="expandedKeys"
            :model-value="initialValueFromTileData"
            :placeholder="cardXNodeXWidgetData?.config.placeholder"
            :selection-mode="isMultiValue ? 'multiple' : 'single'"
            :show-clear="true"
            @update:model-value="onUpdateModelValue($event)"
        />
        <template v-if="showBrowseList">
            <Button
                class="custom-text-button"
                variant="text"
                size="small"
                :disabled="!optionsLoaded || !!optionsError"
                @click="shouldShowBrowseDrawer = true"
            >
                <span>{{ $gettext("Browse List") }}</span>
            </Button>

            <ReferenceSelectBrowseDrawer
                v-model:visible="shouldShowBrowseDrawer"
                :field-label="cardXNodeXWidgetData?.label ?? ''"
                :options="options ?? []"
                :selected-values="selectedValues"
                :is-multi-value="isMultiValue"
                :preferred-language-code="preferredLanguageCode"
                :system-language-code="systemLanguageCode"
                @use="useListItem"
                @add="addListItem"
                @remove="removeListItem"
                @clear="onUpdateModelValue(null)"
            />
        </template>
    </div>
</template>

<style scoped>
.field-with-button {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    inline-size: 100%;
}

.flex-input {
    flex: 1 1 auto;
    min-inline-size: 0;
}

.custom-text-button {
    flex-shrink: 0;
    padding-block: 0.75rem;
    padding-inline: 1rem;
    font-size: 1.1rem;
}
</style>
