<script setup lang="ts">
import Button from "openvue/button";

const {
    label,
    icon = undefined,
    isActive = undefined,
    isDisabled = false,
} = defineProps<{
    label: string;
    icon?: string;
    isActive?: boolean;
    isDisabled?: boolean;
}>();
</script>

<template>
    <!-- aria-disabled rather than disabled, so the button stays in the toolbar's arrow key order -->
    <Button
        class="rich-text-editor-toolbar-button"
        :class="{
            'rich-text-editor-toolbar-button-active': isActive,
            'rich-text-editor-toolbar-button-disabled': isDisabled,
        }"
        severity="secondary"
        size="small"
        :text="true"
        :title="label"
        :aria-label="label"
        :aria-disabled="isDisabled"
    >
        <i
            v-if="icon"
            :class="icon"
            aria-hidden="true"
        />
        <slot />
    </Button>
</template>

<style scoped>
.rich-text-editor-toolbar-button {
    gap: 0.4rem;
    min-inline-size: 3.2rem;
    block-size: 3.2rem;
    padding-block: 0;
    padding-inline: 0.8rem;
}

.rich-text-editor-toolbar-button.rich-text-editor-toolbar-button-active {
    background: var(--p-highlight-background);
    color: var(--p-primary-color);
}

.rich-text-editor-toolbar-button-disabled {
    opacity: 0.35;
    cursor: not-allowed;
}
</style>
