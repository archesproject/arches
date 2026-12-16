<script setup lang="ts">
import {
    computed,
    onBeforeUnmount,
    ref,
    useTemplateRef,
    watch,
    watchEffect,
} from "vue";

import { useGettext } from "vue3-gettext";
import Button from "openvue/button";
import TreeSelect from "openvue/treeselect";

import ReferenceSelectBrowseDrawer from "@/arches_controlled_lists/widgets/ReferenceSelectWidget/components/ReferenceSelectWidgetEditor/components/ReferenceSelectBrowseDrawer/ReferenceSelectBrowseDrawer.vue";

import { useReferenceSelectOptionsStore } from "@/arches_controlled_lists/stores/useReferenceSelectOptionsStore.ts";
import { buildReferenceSelectAliasedNodeData } from "@/arches_controlled_lists/datatypes/reference-select/utils.ts";
import { getItemLabel } from "@/arches_controlled_lists/utils.ts";

import type { ComponentPublicInstance, Ref } from "vue";
import type { TreeExpandedKeys } from "openvue/tree";
import type { TreeNode } from "openvue/treenode";

import type { ReferenceSelectAliasedNodeData } from "@/arches_controlled_lists/datatypes/reference-select/types.ts";
import type {
    ReferenceSelectDatatypeCardXNodeXWidgetData,
    ReferenceSelectDetails,
    ReferenceSelectSelectedValue,
    ReferenceSelectTreeNode,
    ReferenceSelectNodeValue,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

// Wait for a pause in typing before expanding branches to reveal matches:
// expanding re-renders a potentially large tree, which would otherwise block
// every keystroke.
const FILTER_EXPAND_DELAY_MS = 250;
// A one-character filter matches most of a large list, so expanding for it is
// slow and not useful. Only do so if some label is itself a single character.
const DEFAULT_MIN_FILTER_EXPAND_LENGTH = 2;
const SINGLE_CHARACTER_LENGTH = 1;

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

const gettext = useGettext();

const referenceSelectOptionsStore = useReferenceSelectOptionsStore();

const options = ref<ReferenceSelectTreeNode[]>();
const isLoading = ref(false);
const optionsLoaded = ref(false);
const optionsError = ref<string | null>(null);
const expandedKeys: Ref<TreeExpandedKeys> = ref({});
const preFilterExpandedKeys: Ref<TreeExpandedKeys | null> = ref(null);
let filterExpandTimeoutId: ReturnType<typeof setTimeout> | null = null;
const shouldShowBrowseDrawer = ref(false);
const browseListButton =
    useTemplateRef<ComponentPublicInstance>("browseListButton");

const showBrowseList = computed(
    () => cardXNodeXWidgetData?.config.showBrowseList !== false,
);
const isMultiValue = computed(
    () => cardXNodeXWidgetData?.node.config.multiValue === true,
);
const selectedValues = computed<ReferenceSelectSelectedValue[]>(() =>
    (aliasedNodeData?.node_value ?? []).map((item) => ({
        id: item.labels[0].list_item_id,
        label: getItemLabel(item, gettext.current, systemLanguageCode).value,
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

const minFilterExpandLength = computed(() =>
    hasSingleCharacterLabel(options.value ?? [])
        ? SINGLE_CHARACTER_LENGTH
        : DEFAULT_MIN_FILTER_EXPAND_LENGTH,
);

watchEffect(() => {
    getOptions();
});

watch(isLoading, (newValue) => {
    emit("update:isLoading", newValue);
});

onBeforeUnmount(() => {
    cancelPendingFilterExpand();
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
// because of a matching descendant) so the matches are visible. Mirrors the
// Tree's "lenient" filter: a matching branch shows all its children as-is.
// Returns whether any node in `nodes` (or their descendants) matches.
function collectKeysToRevealMatches(
    nodes: TreeNode[],
    filterText: string,
    keysToExpand: TreeExpandedKeys,
): boolean {
    let anyMatch = false;
    for (const node of nodes) {
        const label = String(node.label ?? "").toLocaleLowerCase();
        if (label.includes(filterText)) {
            anyMatch = true;
            continue;
        }
        if (
            node.children?.length &&
            collectKeysToRevealMatches(node.children, filterText, keysToExpand)
        ) {
            keysToExpand[node.key] = true;
            anyMatch = true;
        }
    }
    return anyMatch;
}

function hasSingleCharacterLabel(nodes: TreeNode[]): boolean {
    return nodes.some(
        (node) =>
            String(node.label ?? "").trim().length ===
                SINGLE_CHARACTER_LENGTH ||
            hasSingleCharacterLabel(node.children ?? []),
    );
}

// Driven by the filter input's `input` event rather than the Tree's `filter`
// event: the Tree applies the filter text on `input` but only emits `filter`
// on `keyup`, so in between it renders with stale expanded keys. On clearing
// the filter that meant rendering the full list with nearly every branch
// expanded, which is very slow for large lists.
// Clearing the filter (or shortening it below the minimum length) restores
// the collapsed state synchronously, before the Tree re-renders; expanding
// for a longer filter is debounced.
function onFilterInput(event: Event): void {
    const filterText = (event.target as HTMLInputElement).value
        .trim()
        .toLocaleLowerCase();
    cancelPendingFilterExpand();
    if (filterText.length < minFilterExpandLength.value) {
        restorePreFilterExpandedKeys();
        return;
    }
    filterExpandTimeoutId = setTimeout(() => {
        filterExpandTimeoutId = null;
        expandToRevealMatches(filterText);
    }, FILTER_EXPAND_DELAY_MS);
}

function cancelPendingFilterExpand(): void {
    if (filterExpandTimeoutId !== null) {
        clearTimeout(filterExpandTimeoutId);
        filterExpandTimeoutId = null;
    }
}

function onHide(): void {
    cancelPendingFilterExpand();
    restorePreFilterExpandedKeys();
}

function expandToRevealMatches(filterText: string): void {
    if (preFilterExpandedKeys.value === null) {
        preFilterExpandedKeys.value = expandedKeys.value;
    }
    const keysToExpand: TreeExpandedKeys = {};
    collectKeysToRevealMatches(options.value ?? [], filterText, keysToExpand);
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
                gettext.current,
                systemLanguageCode,
            ),
        );
        return;
    }

    const nodeValue: ReferenceSelectNodeValue[] = [];

    for (const updatedListItemId of Object.keys(updatedValue)) {
        // An item removed from its list has no option to rebuild it from.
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
            gettext.current,
            systemLanguageCode,
        ),
    );
}

function replaceValueWithListItem(listItemId: string): void {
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
    onUpdateModelValue(Object.keys(remaining).length > 0 ? remaining : null);
}

function onBrowseDrawerVisibilityChange(isVisible: boolean): void {
    shouldShowBrowseDrawer.value = isVisible;
    if (!isVisible) {
        browseListButton.value?.$el.focus();
    }
}
</script>

<template>
    <div class="field-with-button">
        <TreeSelect
            v-model:expanded-keys="expandedKeys"
            class="flex-input"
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
            :selection-mode="isMultiValue ? 'multiple' : 'single'"
            :show-clear="true"
            :pt="{
                pcTree: { pcFilterInput: { root: { onInput: onFilterInput } } },
            }"
            @hide="onHide"
            @update:model-value="onUpdateModelValue($event)"
        />
        <template v-if="showBrowseList">
            <Button
                ref="browseListButton"
                class="custom-text-button"
                variant="text"
                size="small"
                :disabled="!optionsLoaded || optionsError !== null"
                @click="shouldShowBrowseDrawer = true"
            >
                <span>{{ $gettext("Browse List") }}</span>
            </Button>

            <ReferenceSelectBrowseDrawer
                :visible="shouldShowBrowseDrawer"
                :field-label="cardXNodeXWidgetData?.label ?? ''"
                :options="options ?? []"
                :selected-values="selectedValues"
                :is-multi-value="isMultiValue"
                :preferred-language-code="gettext.current"
                :system-language-code="systemLanguageCode"
                @update:visible="onBrowseDrawerVisibilityChange"
                @use="replaceValueWithListItem"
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
