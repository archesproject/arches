<script setup lang="ts">
import { ref, useTemplateRef } from "vue";

import { useGettext } from "vue3-gettext";

import Button from "openvue/button";
import InputText from "openvue/inputtext";
import Popover from "openvue/popover";

import ToolbarButton from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/components/ToolbarButton.vue";

import { MAXIMISED_Z_INDEX } from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/constants.ts";

import type { Editor } from "@tiptap/core";

const { editor, isActive = false } = defineProps<{
    editor: Editor;
    isActive?: boolean;
}>();

const { $gettext } = useGettext();

const popover = useTemplateRef<InstanceType<typeof Popover>>("popover");
const isOpen = ref(false);
const linkUrl = ref("");

function togglePopover(event: Event): void {
    linkUrl.value = editor.getAttributes("link").href ?? "";
    popover.value!.toggle(event);
}

function applyLink(): void {
    const href = linkUrl.value.trim();
    const chain = editor.chain().focus().extendMarkRange("link");
    if (!href) {
        chain.unsetLink().run();
    } else if (editor.state.selection.empty && !editor.isActive("link")) {
        chain
            .insertContent({
                type: "text",
                text: href,
                marks: [{ type: "link", attrs: { href } }],
            })
            .run();
    } else {
        chain.setLink({ href }).run();
    }
    popover.value!.hide();
}

function openLink(): void {
    if (linkUrl.value) {
        window.open(linkUrl.value, "_blank", "noopener");
    }
}

function removeLink(): void {
    editor.chain().focus().extendMarkRange("link").unsetLink().run();
    popover.value!.hide();
}
</script>

<template>
    <ToolbarButton
        :label="$gettext('Link')"
        icon="fa fa-link"
        :is-active="isActive"
        tabindex="-1"
        aria-haspopup="dialog"
        :aria-expanded="isOpen"
        @click="togglePopover"
    />
    <Popover
        ref="popover"
        class="rich-text-editor-popover"
        :base-z-index="MAXIMISED_Z_INDEX"
        @show="isOpen = true"
        @hide="isOpen = false"
    >
        <div class="link-popover">
            <InputText
                v-model="linkUrl"
                class="link-popover-input"
                type="url"
                autofocus
                size="small"
                :placeholder="$gettext('Paste a link')"
                :aria-label="$gettext('Link URL')"
                @keydown.enter.prevent="applyLink"
            />
            <Button
                icon="fa fa-external-link"
                severity="secondary"
                size="small"
                :text="true"
                :title="$gettext('Open link')"
                :aria-label="$gettext('Open link')"
                @click="openLink"
            />
            <Button
                icon="fa fa-check"
                severity="secondary"
                size="small"
                :text="true"
                :title="$gettext('Apply link')"
                :aria-label="$gettext('Apply link')"
                @click="applyLink"
            />
            <Button
                icon="fa fa-trash"
                severity="secondary"
                size="small"
                :text="true"
                :title="$gettext('Remove link')"
                :aria-label="$gettext('Remove link')"
                @click="removeLink"
            />
        </div>
    </Popover>
</template>

<style scoped>
.link-popover {
    display: flex;
    gap: 0.2rem;
}

.link-popover-input {
    inline-size: 24rem;
}
</style>
