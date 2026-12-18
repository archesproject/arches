<script setup lang="ts">
import { computed } from "vue";

import { buildPreferredLanguageDisplayValue } from "@/arches_controlled_lists/datatypes/reference-select/utils.ts";

import type { ReferenceSelectAliasedNodeData } from "@/arches_controlled_lists/datatypes/reference-select/types";

const { aliasedNodeData = null, preferredLanguageCode } = defineProps<{
    aliasedNodeData?: ReferenceSelectAliasedNodeData | null;
    preferredLanguageCode: string;
}>();

const displayValue = computed(function () {
    const nodeValue = aliasedNodeData?.node_value;
    if (!nodeValue?.length) {
        return aliasedNodeData?.display_value;
    }
    return (
        buildPreferredLanguageDisplayValue(nodeValue, preferredLanguageCode) ??
        aliasedNodeData?.display_value
    );
});
</script>

<template>
    <span>{{ displayValue }}</span>
</template>
