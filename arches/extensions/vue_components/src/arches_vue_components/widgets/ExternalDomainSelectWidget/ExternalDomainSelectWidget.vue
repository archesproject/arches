<script setup lang="ts">
import { computed, ref, watch } from "vue";

import ExternalDomainSelectWidgetEditor from "@/arches_vue_components/widgets/ExternalDomainSelectWidget/components/ExternalDomainSelectWidgetEditor.vue";
import ExternalDomainSelectWidgetViewer from "@/arches_vue_components/widgets/ExternalDomainSelectWidget/components/ExternalDomainSelectWidgetViewer.vue";

import { EDIT, VIEW } from "@/arches_vue_components/widgets/constants.ts";
import { fetchExternalDomainOptions } from "@/arches_vue_components/datatypes/external-domain/api.ts";
import { buildExternalDomainAliasedNodeData } from "@/arches_vue_components/datatypes/external-domain/utils.ts";

import type {
    ExternalDomainAliasedNodeData,
    ExternalDomainOption,
    ExternalDomainOptionId,
} from "@/arches_vue_components/datatypes/external-domain/types.ts";
import type { ExternalDomainSelectWidgetProps } from "@/arches_vue_components/widgets/ExternalDomainSelectWidget/types.ts";

const { aliasedNodeData, cardXNodeXWidgetData, value } =
    defineProps<ExternalDomainSelectWidgetProps>();

const emit = defineEmits<{
    "update:isLoading": [isLoading: boolean];
    "update:value": [updatedValue: ExternalDomainOptionId | null];
    "update:aliasedNodeData": [updatedValue: ExternalDomainAliasedNodeData];
    initialized: [updatedValue: ExternalDomainAliasedNodeData];
    ready: [];
}>();

const options = ref<ExternalDomainOption[]>([]);
const isOptionsLoading = ref(true);
const fetchError = ref<string | null>(null);

const datatype = cardXNodeXWidgetData?.node.datatype;
if (datatype) {
    fetchExternalDomainOptions(datatype)
        .then((fetchedOptions) => {
            options.value = fetchedOptions;
        })
        .catch((error) => {
            fetchError.value =
                error instanceof Error ? error.message : String(error);
        })
        .finally(() => {
            isOptionsLoading.value = false;
        });
} else {
    isOptionsLoading.value = false;
}

const resolvedAliasedNodeData = computed(() => {
    if (aliasedNodeData) {
        return aliasedNodeData;
    }
    if (isOptionsLoading.value) {
        return null;
    }
    return buildExternalDomainAliasedNodeData(value ?? null, options.value);
});

watch(isOptionsLoading, (isLoading) => emit("update:isLoading", isLoading), {
    immediate: true,
});

if (resolvedAliasedNodeData.value) {
    emit("initialized", resolvedAliasedNodeData.value);
    emit("ready");
} else {
    watch(
        resolvedAliasedNodeData,
        (updatedAliasedNodeData) => {
            if (!updatedAliasedNodeData) {
                return;
            }
            emit("initialized", updatedAliasedNodeData);
            emit("ready");
        },
        { once: true },
    );
}

function onUpdateAliasedNodeData(
    updatedAliasedNodeData: ExternalDomainAliasedNodeData,
) {
    emit("update:aliasedNodeData", updatedAliasedNodeData);
    emit("update:value", updatedAliasedNodeData.node_value);
}
</script>

<template>
    <ExternalDomainSelectWidgetEditor
        v-if="mode === EDIT"
        :card-x-node-x-widget-data="cardXNodeXWidgetData"
        :aliased-node-data="resolvedAliasedNodeData"
        :options="options"
        :loading="isOptionsLoading"
        :fetch-error="fetchError"
        @update:aliased-node-data="onUpdateAliasedNodeData"
    />
    <ExternalDomainSelectWidgetViewer
        v-if="mode === VIEW"
        :aliased-node-data="resolvedAliasedNodeData"
    />
</template>
