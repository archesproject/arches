<script setup lang="ts">
import { computed } from "vue";
import Message from "openvue/message";
import Select from "openvue/select";

import {
    buildExternalDomainAliasedNodeData,
    findExternalDomainOption,
} from "@/arches_vue_components/datatypes/external-domain/utils.ts";

import type { CardXNodeXWidgetData } from "@/arches_vue_components/types.ts";
import type {
    ExternalDomainAliasedNodeData,
    ExternalDomainOption,
    ExternalDomainOptionId,
} from "@/arches_vue_components/datatypes/external-domain/types.ts";

const {
    aliasedNodeData,
    cardXNodeXWidgetData = undefined,
    options,
    loading = false,
    fetchError = null,
} = defineProps<{
    cardXNodeXWidgetData?: CardXNodeXWidgetData;
    aliasedNodeData: ExternalDomainAliasedNodeData | null;
    options: ExternalDomainOption[];
    loading?: boolean;
    fetchError?: string | null;
}>();

const emit = defineEmits<{
    (
        event: "update:aliasedNodeData",
        updatedValue: ExternalDomainAliasedNodeData,
    ): void;
}>();

const selectedId = computed(
    () =>
        findExternalDomainOption(aliasedNodeData?.node_value ?? null, options)
            ?.id ?? null,
);

function onUpdateModelValue(updatedValue: ExternalDomainOptionId | null) {
    emit(
        "update:aliasedNodeData",
        buildExternalDomainAliasedNodeData(updatedValue ?? null, options),
    );
}
</script>

<template>
    <Message
        v-if="fetchError"
        severity="error"
        size="small"
        variant="simple"
    >
        <span>
            {{
                $gettext(
                    "Unable to load options: %{message}",
                    { message: fetchError },
                    true,
                )
            }}
        </span>
    </Message>
    <Select
        v-else
        option-value="id"
        option-label="text"
        :input-id="cardXNodeXWidgetData?.node.alias"
        :options="options"
        :loading="loading"
        :placeholder="cardXNodeXWidgetData?.config.placeholder"
        :fluid="true"
        :filter="true"
        :show-clear="true"
        :model-value="selectedId"
        @update:model-value="onUpdateModelValue($event)"
    />
</template>
