<script setup lang="ts">
import { computed, ref, useId, watch, watchEffect } from "vue";

import { useGettext } from "vue3-gettext";
import Button from "openvue/button";
import CheckboxGroup from "openvue/checkboxgroup";
import RadioButtonGroup from "openvue/radiobuttongroup";

import ReferenceCheckboxItem from "@/arches_controlled_lists/widgets/ReferenceCheckboxWidget/components/ReferenceCheckboxItem.vue";

import { useReferenceSelectOptionsStore } from "@/arches_controlled_lists/stores/useReferenceSelectOptionsStore.ts";
import {
    buildReferenceSelectAliasedNodeData,
    matchesLanguage,
} from "@/arches_controlled_lists/datatypes/reference-select/utils.ts";

import type {
    ReferenceSelectAliasedNodeData,
    ReferenceSelectDetails,
    ReferenceSelectNodeValue,
    ReferenceSelectTreeNode,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";
import type { ReferenceCheckboxCardXNodeXWidgetData } from "@/arches_controlled_lists/widgets/ReferenceCheckboxWidget/types.ts";

const {
    aliasedNodeData = null,
    cardXNodeXWidgetData = undefined,
    graphSlug = undefined,
    nodeAlias = undefined,
    systemLanguageCode,
} = defineProps<{
    aliasedNodeData?: ReferenceSelectAliasedNodeData | null;
    cardXNodeXWidgetData?: ReferenceCheckboxCardXNodeXWidgetData;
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

const inputIdPrefix = useId();

const options = ref<ReferenceSelectTreeNode[]>([]);
const isLoading = ref(false);
const optionsLoaded = ref(false);
const optionsError = ref<string | null>(null);

const isMultiValue = computed(
    () => cardXNodeXWidgetData?.node.config.multiValue === true,
);
const labelValueType = computed(
    () => cardXNodeXWidgetData?.config.labelValueType ?? "",
);
const choices = computed(() => options.value.map(optionAsChoice));
const selectedListItemIds = computed(() =>
    (aliasedNodeData?.node_value ?? []).map(
        (item) => item.labels[0].list_item_id,
    ),
);
const selectedListItemId = computed(() => selectedListItemIds.value[0] ?? null);

watchEffect(() => {
    getOptions();
});

watch(isLoading, (newValue) => {
    emit("update:isLoading", newValue);
});

function optionAsChoice(
    item: ReferenceSelectTreeNode,
): ReferenceSelectTreeNode {
    const details = item as unknown as ReferenceSelectDetails;
    return {
        key: details.list_item_id,
        label: getChoiceLabel(details),
        children: item.children.map(optionAsChoice),
        data: details,
    };
}

function getChoiceLabel(details: ReferenceSelectDetails): string {
    if (details.guide) {
        return details.display_value;
    }
    const note = details.note_values?.find(
        (value) =>
            value.valuetype_id === labelValueType.value &&
            matchesLanguage(value.language_id, gettext.current),
    );
    return note?.value ?? details.display_value;
}

function findChoice(
    nodes: ReferenceSelectTreeNode[],
    listItemId: string,
): ReferenceSelectTreeNode | undefined {
    for (const node of nodes) {
        if (node.key === listItemId) {
            return node;
        }
        const match = findChoice(node.children, listItemId);
        if (match) {
            return match;
        }
    }
    return undefined;
}

async function getOptions(): Promise<void> {
    try {
        if (optionsLoaded.value) {
            return;
        }
        if (!graphSlug || !nodeAlias) {
            return;
        }

        isLoading.value = true;

        options.value = await referenceSelectOptionsStore.fetchWidgetOptions(
            graphSlug,
            nodeAlias,
            labelValueType.value !== "",
        );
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

function onUpdateSelection(listItemIds: string[]): void {
    const nodeValue: ReferenceSelectNodeValue[] = [];

    for (const listItemId of listItemIds) {
        const choice = findChoice(choices.value, listItemId);
        if (choice) {
            nodeValue.push({
                list_id: cardXNodeXWidgetData!.node.config.controlledList,
                labels: choice.data.list_item_values,
                uri: choice.data.uri,
            });
            continue;
        }

        const storedValue = aliasedNodeData?.node_value?.find(
            (item) => item.labels[0].list_item_id === listItemId,
        );
        if (storedValue) {
            nodeValue.push(storedValue);
        }
    }

    emit(
        "update:aliasedNodeData",
        buildReferenceSelectAliasedNodeData(
            nodeValue.length > 0 ? nodeValue : null,
            gettext.current,
            systemLanguageCode,
        ),
    );
}
</script>

<template>
    <span v-if="optionsError">{{ optionsError }}</span>
    <CheckboxGroup
        v-else-if="isMultiValue"
        class="reference-checkbox-options"
        role="group"
        :aria-label="cardXNodeXWidgetData?.label"
        :model-value="selectedListItemIds"
        @update:model-value="onUpdateSelection"
    >
        <ReferenceCheckboxItem
            v-for="choice in choices"
            :key="choice.key"
            :choice="choice"
            :input-id-prefix="inputIdPrefix"
            :is-multi-value="true"
        />
    </CheckboxGroup>
    <div
        v-else
        class="reference-checkbox-single-value"
    >
        <RadioButtonGroup
            class="reference-checkbox-options"
            role="radiogroup"
            :aria-label="cardXNodeXWidgetData?.label"
            :model-value="selectedListItemId"
            @update:model-value="onUpdateSelection([$event])"
        >
            <ReferenceCheckboxItem
                v-for="choice in choices"
                :key="choice.key"
                :choice="choice"
                :input-id-prefix="inputIdPrefix"
                :is-multi-value="false"
            />
        </RadioButtonGroup>
        <Button
            v-if="selectedListItemId !== null"
            class="reference-checkbox-clear"
            variant="text"
            size="small"
            :label="$gettext('Clear')"
            @click="onUpdateSelection([])"
        />
    </div>
</template>

<style scoped>
.reference-checkbox-options,
.reference-checkbox-single-value {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
}

.reference-checkbox-clear {
    align-self: flex-start;
}
</style>
