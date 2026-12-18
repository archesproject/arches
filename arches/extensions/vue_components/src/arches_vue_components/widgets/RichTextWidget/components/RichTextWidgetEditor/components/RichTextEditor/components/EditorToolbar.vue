<script setup lang="ts">
import { computed, nextTick } from "vue";

import { useGettext } from "vue3-gettext";

import ImagePopover from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/components/ImagePopover.vue";
import LinkPopover from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/components/LinkPopover.vue";
import ToolbarButton from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/components/ToolbarButton.vue";
import ToolbarMenu from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/components/ToolbarMenu.vue";

import { TOOLBAR_ITEMS } from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/constants.ts";

import type { Editor } from "@tiptap/core";

import type {
    ToolbarItemState,
    ToolbarOption,
} from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/types.ts";

const TOGGLE_SOURCE_EVENT = "toggle-source" as const;
const TOGGLE_MAX_EVENT = "toggle-max" as const;

const { editor, state, isSourceMode, isMax } = defineProps<{
    editor: Editor;
    state: Record<string, ToolbarItemState>;
    isSourceMode: boolean;
    isMax: boolean;
}>();

const emit = defineEmits<{
    (event: typeof TOGGLE_SOURCE_EVENT): void;
    (event: typeof TOGGLE_MAX_EVENT): void;
}>();

const { $gettext } = useGettext();

const formattingButtons = computed<ToolbarOption[]>(() => [
    { name: "bold", label: $gettext("Bold"), icon: "fa fa-bold" },
    { name: "italic", label: $gettext("Italic"), icon: "fa fa-italic" },
    {
        name: "underline",
        label: $gettext("Underline"),
        icon: "fa fa-underline",
    },
    {
        name: "strike",
        label: $gettext("Strikethrough"),
        icon: "fa fa-strikethrough",
    },
    {
        name: "subscript",
        label: $gettext("Subscript"),
        icon: "fa fa-subscript",
    },
    {
        name: "superscript",
        label: $gettext("Superscript"),
        icon: "fa fa-superscript",
    },
    {
        name: "removeFormat",
        label: $gettext("Remove format"),
        icon: "fa fa-eraser",
    },
]);
const listButtons = computed<ToolbarOption[]>(() => [
    {
        name: "orderedList",
        label: $gettext("Numbered list"),
        icon: "fa fa-list-ol",
    },
    {
        name: "bulletList",
        label: $gettext("Bulleted list"),
        icon: "fa fa-list-ul",
    },
    {
        name: "decreaseIndent",
        label: $gettext("Decrease indent"),
        icon: "fa fa-outdent",
    },
    {
        name: "indent",
        label: $gettext("Increase indent"),
        icon: "fa fa-indent",
    },
    {
        name: "blockquote",
        label: $gettext("Block quote"),
        icon: "fa fa-quote-left",
    },
]);
const historyButtons = computed<ToolbarOption[]>(() => [
    { name: "undo", label: $gettext("Undo"), icon: "fa fa-undo" },
    { name: "redo", label: $gettext("Redo"), icon: "fa fa-repeat" },
]);
const tableOptions = computed<ToolbarOption[]>(() => [
    { name: "insertTable", label: $gettext("Insert table") },
    { name: "addRowBefore", label: $gettext("Insert row above") },
    { name: "addRowAfter", label: $gettext("Insert row below") },
    { name: "deleteRow", label: $gettext("Delete row") },
    { name: "addColumnBefore", label: $gettext("Insert column before") },
    { name: "addColumnAfter", label: $gettext("Insert column after") },
    { name: "deleteColumn", label: $gettext("Delete column") },
    { name: "toggleHeaderRow", label: $gettext("Toggle header row") },
    { name: "deleteTable", label: $gettext("Delete table") },
]);
const formatOptions = computed<ToolbarOption[]>(() => [
    { name: "paragraph", label: $gettext("Paragraph") },
    { name: "heading1", label: $gettext("Heading 1") },
    { name: "heading2", label: $gettext("Heading 2") },
    { name: "heading3", label: $gettext("Heading 3") },
    { name: "heading4", label: $gettext("Heading 4") },
    { name: "heading5", label: $gettext("Heading 5") },
    { name: "heading6", label: $gettext("Heading 6") },
    { name: "codeBlock", label: $gettext("Formatted") },
]);

function run(name: string): void {
    TOOLBAR_ITEMS[name].command!(editor.chain().focus()).run();
}

// maximising moves the editor in or out of a Teleport, which loses focus
async function toggleMax(event: MouseEvent): Promise<void> {
    const button = event.currentTarget as HTMLElement;
    emit(TOGGLE_MAX_EVENT);
    await nextTick();
    button.focus();
}

// accessibility - get the toolbar + buttons for tab and arrow key selection
function getButtons(toolbar: HTMLElement): HTMLElement[] {
    return Array.from(
        toolbar.querySelectorAll<HTMLElement>(
            ".editor-toolbar-group:not([inert]) .rich-text-editor-toolbar-button",
        ),
    );
}

function onFocusin(event: FocusEvent): void {
    const buttons = getButtons(event.currentTarget as HTMLElement);
    if (buttons.includes(event.target as HTMLElement)) {
        for (const button of buttons) {
            button.tabIndex = button === event.target ? 0 : -1;
        }
    }
}

function onKeydown(event: KeyboardEvent): void {
    const buttons = getButtons(event.currentTarget as HTMLElement);
    const index = buttons.indexOf(event.target as HTMLElement);
    if (index === -1) {
        return;
    }
    // the arrow keys wrap round from one end of the toolbar to the other
    if (event.key === "ArrowRight") {
        event.preventDefault();
        (buttons[index + 1] ?? buttons[0]).focus();
    } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        (buttons[index - 1] ?? buttons[buttons.length - 1]).focus();
    }
}
</script>

<template>
    <div
        class="editor-toolbar"
        role="toolbar"
        :aria-label="$gettext('Formatting')"
        @keydown="onKeydown"
        @focusin="onFocusin"
    >
        <div
            class="editor-toolbar-group"
            :inert="isSourceMode"
        >
            <ToolbarButton
                v-for="(button, index) in formattingButtons"
                :key="button.name"
                :label="button.label"
                :icon="button.icon"
                :is-active="state[button.name].isActive"
                :is-disabled="state[button.name].isDisabled"
                :aria-pressed="state[button.name].isActive"
                :tabindex="index === 0 ? 0 : -1"
                @click="run(button.name)"
            />
        </div>

        <div
            class="editor-toolbar-group"
            :inert="isSourceMode"
        >
            <LinkPopover
                :editor="editor"
                :is-active="state.link.isActive"
            />
            <ImagePopover
                :editor="editor"
                :is-active="state.image.isActive"
            />
            <ToolbarMenu
                :label="$gettext('Table')"
                icon="fa fa-table"
                :options="tableOptions"
                :state="state"
                @select="run"
            />
            <ToolbarButton
                :label="$gettext('Insert horizontal line')"
                icon="fa fa-minus"
                :is-disabled="state.horizontalRule.isDisabled"
                tabindex="-1"
                @click="run('horizontalRule')"
            />
        </div>

        <div
            class="editor-toolbar-group"
            :inert="isSourceMode"
        >
            <ToolbarButton
                v-for="button in listButtons"
                :key="button.name"
                :label="button.label"
                :icon="button.icon"
                :is-active="state[button.name].isActive"
                :is-disabled="state[button.name].isDisabled"
                :aria-pressed="state[button.name].isActive"
                tabindex="-1"
                @click="run(button.name)"
            />
        </div>

        <div
            class="editor-toolbar-group"
            :inert="isSourceMode"
        >
            <ToolbarMenu
                :label="$gettext('Format')"
                :options="formatOptions"
                :state="state"
                @select="run"
            />
        </div>

        <div
            class="editor-toolbar-group"
            :inert="isSourceMode"
        >
            <ToolbarButton
                v-for="button in historyButtons"
                :key="button.name"
                :label="button.label"
                :icon="button.icon"
                :is-disabled="state[button.name].isDisabled"
                tabindex="-1"
                @click="run(button.name)"
            />
        </div>

        <div class="editor-toolbar-group">
            <ToolbarButton
                :label="$gettext('Source')"
                icon="fa fa-code"
                :is-active="isSourceMode"
                :aria-pressed="isSourceMode"
                tabindex="-1"
                @click="emit(TOGGLE_SOURCE_EVENT)"
            />
            <ToolbarButton
                :label="$gettext('Maximise')"
                icon="fa fa-expand"
                :is-active="isMax"
                :aria-pressed="isMax"
                tabindex="-1"
                @click="toggleMax"
            />
        </div>
    </div>
</template>

<style scoped>
.editor-toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.4rem;
    padding-block: 0.6rem;
    padding-inline: 0.8rem;
    border-block-end: 0.1rem solid var(--p-content-border-color);
}

.editor-toolbar-group[inert] {
    opacity: 0.4;
}

.editor-toolbar-group {
    display: flex;
    align-items: center;
}

.editor-toolbar-group + .editor-toolbar-group {
    padding-inline-start: 0.6rem;
    border-inline-start: 0.1rem solid var(--p-content-border-color);
}
</style>
