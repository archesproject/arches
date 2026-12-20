<script setup lang="ts">
import { computed, ref, useTemplateRef } from "vue";

import { useGettext } from "vue3-gettext";

import DOMPurify from "dompurify";

import Textarea from "openvue/textarea";

import EditorToolbar from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/components/EditorToolbar.vue";
import { MAXIMISED_Z_INDEX } from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/constants.ts";
import { useTiptapEditor } from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/composables/useTiptapEditor.ts";
import type { RichTextEditorEmit } from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/composables/useTiptapEditor.ts";

const {
    modelValue,
    label,
    placeholder = "",
    direction = undefined,
} = defineProps<{
    modelValue: string;
    label: string;
    placeholder?: string;
    direction?: "ltr" | "rtl";
}>();

const emit = defineEmits<RichTextEditorEmit>();

const { $gettext } = useGettext();

const contentElement = useTemplateRef<HTMLDivElement>("contentElement");

const {
    editor,
    state,
    isEmpty,
    isSourceMode,
    source,
    toggleSource,
    setSource,
} = useTiptapEditor(
    {
        modelValue: () => modelValue,
        label: () => label,
    },
    emit,
    contentElement,
);

// maximise the editor to fill the browser window
const isMax = ref(false);

const cleanPlaceholder = computed(() =>
    DOMPurify.sanitize(placeholder, { USE_PROFILES: { html: true } }),
);

function toggleMax(): void {
    isMax.value = !isMax.value;
}
</script>

<template>
    <!--
     when maximised the editor moves to the end of the page so position: fixed still fills the 
     window even when inside a dialog 
    -->
    <Teleport
        to="body"
        :disabled="!isMax"
    >
        <div
            class="rich-text-editor"
            :class="{ 'rich-text-editor-max': isMax }"
            data-arches-core
        >
            <EditorToolbar
                :editor="editor"
                :state="state"
                :is-source-mode="isSourceMode"
                :is-max="isMax"
                @toggle-source="toggleSource"
                @toggle-max="toggleMax"
            />
            <div
                v-show="!isSourceMode"
                ref="contentElement"
                class="rich-text-editor-content"
                :dir="direction"
            >
                <!-- eslint-disable vue/no-v-html -->
                <div
                    v-show="isEmpty"
                    class="rich-text-editor-placeholder"
                    v-html="cleanPlaceholder"
                ></div>
                <!-- eslint-enable vue/no-v-html -->
            </div>
            <Textarea
                v-show="isSourceMode"
                class="rich-text-editor-source"
                :model-value="source"
                :aria-label="$gettext('HTML source')"
                @update:model-value="setSource($event ?? '')"
            />
        </div>
    </Teleport>
</template>

<style>
.rich-text-editor,
.rich-text-editor-popover,
.rich-text-editor-menu {
    --rich-text-editor-font-size: 1.4rem;
    --p-button-sm-font-size: var(--rich-text-editor-font-size);
    --p-inputtext-sm-font-size: var(--rich-text-editor-font-size);
    --p-form-field-sm-font-size: var(--rich-text-editor-font-size);
    font-size: var(--rich-text-editor-font-size);
}
</style>

<style scoped>
.rich-text-editor {
    border: 0.1rem solid var(--p-content-border-color);
    border-radius: var(--p-content-border-radius);
    background: var(--p-content-background);
    color: var(--p-text-color);
}

.rich-text-editor.rich-text-editor-max {
    position: fixed;
    inset: 0;
    z-index: v-bind(MAXIMISED_Z_INDEX);
    display: flex;
    flex-direction: column;
    border-radius: 0;
}

.rich-text-editor-content,
.rich-text-editor-source {
    block-size: 25rem;
    min-block-size: 25rem;
    resize: vertical;
}

.rich-text-editor-max .rich-text-editor-content,
.rich-text-editor-max .rich-text-editor-source {
    flex: 1;
    block-size: auto;
    resize: none;
}

.rich-text-editor-content {
    position: relative;
    overflow-y: auto;
}

.rich-text-editor-source {
    display: block;
    inline-size: 100%;
    border: none;
    border-radius: 0;
    font-family: monospace;
    font-size: var(--rich-text-editor-font-size);
}

/* the editing area is created by Tiptap, not Vue, so it needs :deep() */
.rich-text-editor-content :deep(.tiptap),
.rich-text-editor-placeholder,
.rich-text-editor-source {
    padding-block: 1.2rem;
    padding-inline: 1.6rem;
    line-height: 1.6;
}

.rich-text-editor-content :deep(.tiptap) {
    min-block-size: 100%;
    outline: none;
}

.rich-text-editor-placeholder {
    position: absolute;
    inset-block-start: 0;
    inset-inline: 0;
    color: var(--p-text-muted-color);
    pointer-events: none;
}

.rich-text-editor-content :deep(p) {
    margin-block: 0 1rem;
}

.rich-text-editor-content :deep(.tiptap a) {
    color: var(--p-primary-color);
    text-decoration: underline;
}

.rich-text-editor-content :deep(.tiptap table) {
    border-collapse: collapse;
}

.rich-text-editor-content :deep(.tiptap td),
.rich-text-editor-content :deep(.tiptap th) {
    min-inline-size: 2em;
    padding-block: 0.6rem;
    padding-inline: 0.8rem;
    border: 0.1rem solid var(--p-content-border-color);
}

.rich-text-editor-content :deep(.tiptap img) {
    max-inline-size: 100%;
}
</style>
