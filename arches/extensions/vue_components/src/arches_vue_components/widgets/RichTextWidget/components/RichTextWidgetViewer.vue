<script setup lang="ts">
import { computed } from "vue";

import DOMPurify from "dompurify";

import type { StringAliasedNodeData } from "@/arches_vue_components/datatypes/string/types.ts";

const { aliasedNodeData } = defineProps<{
    aliasedNodeData: StringAliasedNodeData;
}>();

const cleanHtml = computed(() =>
    DOMPurify.sanitize(aliasedNodeData?.display_value ?? "", {
        USE_PROFILES: { html: true },
    }),
);
</script>

<template>
    <!-- eslint-disable vue/no-v-html -->
    <div
        class="rich-text-viewer"
        v-html="cleanHtml"
    ></div>
    <!-- eslint-enable vue/no-v-html -->
</template>

<style scoped>
.rich-text-viewer :deep(p) {
    margin-block: 0 1rem;
}

.rich-text-viewer :deep(a) {
    color: var(--p-primary-color);
    text-decoration: underline;
}

.rich-text-viewer :deep(table) {
    border-collapse: collapse;
}

.rich-text-viewer :deep(td),
.rich-text-viewer :deep(th) {
    min-inline-size: 2em;
    padding-block: 0.6rem;
    padding-inline: 0.8rem;
    border: 0.1rem solid var(--p-content-border-color);
}

.rich-text-viewer :deep(img) {
    max-inline-size: 100%;
}
</style>
