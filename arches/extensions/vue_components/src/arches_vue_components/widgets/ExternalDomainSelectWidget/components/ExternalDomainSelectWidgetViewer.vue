<script setup lang="ts">
import type { ExternalDomainAliasedNodeData } from "@/arches_vue_components/datatypes/external-domain/types.ts";

defineProps<{
    aliasedNodeData?: ExternalDomainAliasedNodeData | null;
}>();
</script>

<template>
    <div>{{ aliasedNodeData?.display_value }}</div>
</template>
