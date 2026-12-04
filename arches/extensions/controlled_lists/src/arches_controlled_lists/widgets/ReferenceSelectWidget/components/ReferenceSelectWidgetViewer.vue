<script setup lang="ts">
import { computed } from "vue";

import { buildReferenceSelectDisplayValue } from "@/arches_controlled_lists/datatypes/reference-select/utils.ts";

import type { ReferenceSelectAliasedNodeData } from "@/arches_controlled_lists/datatypes/reference-select/types";

const {
    aliasedNodeData = null,
    preferredLanguageCode,
    systemLanguageCode,
} = defineProps<{
    aliasedNodeData?: ReferenceSelectAliasedNodeData | null;
    preferredLanguageCode: string;
    systemLanguageCode: string;
}>();

const displayValue = computed(function () {
    if (!aliasedNodeData?.node_value?.length) {
        return aliasedNodeData?.display_value;
    }
    return buildReferenceSelectDisplayValue(
        aliasedNodeData.node_value,
        preferredLanguageCode,
        systemLanguageCode,
    );
});
</script>

<template>
    <span>{{ displayValue }}</span>
</template>
