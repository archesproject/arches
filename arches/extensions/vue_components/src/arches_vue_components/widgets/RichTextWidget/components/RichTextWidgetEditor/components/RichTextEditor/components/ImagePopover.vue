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
const imageUrl = ref("");
const imageAlt = ref("");
const imageWidth = ref("");
const imageHeight = ref("");

function togglePopover(event: Event): void {
    const { src, alt, width, height } = editor.getAttributes("image");
    imageUrl.value = src ?? "";
    imageAlt.value = alt ?? "";
    imageWidth.value = width ?? "";
    imageHeight.value = height ?? "";
    popover.value!.toggle(event);
}

function applyImage(): void {
    const src = imageUrl.value.trim();
    if (src) {
        editor
            .chain()
            .focus()
            .setImage({
                src,
                alt: imageAlt.value.trim(),
                width: Number(imageWidth.value) || undefined,
                height: Number(imageHeight.value) || undefined,
            })
            .run();
    }
    popover.value!.hide();
}

function removeImage(): void {
    if (editor.isActive("image")) {
        editor.chain().focus().deleteSelection().run();
    }
    popover.value!.hide();
}
</script>

<template>
    <ToolbarButton
        :label="$gettext('Image')"
        icon="fa fa-picture-o"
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
        <div class="image-popover">
            <InputText
                v-model="imageUrl"
                type="url"
                autofocus
                size="small"
                :placeholder="$gettext('Image URL')"
                :aria-label="$gettext('Image URL')"
                @keydown.enter.prevent="applyImage"
            />
            <InputText
                v-model="imageAlt"
                size="small"
                :placeholder="$gettext('Alt text')"
                :aria-label="$gettext('Alt text')"
                @keydown.enter.prevent="applyImage"
            />
            <div class="image-popover-row">
                <InputText
                    v-model="imageWidth"
                    class="image-popover-size"
                    type="number"
                    min="1"
                    size="small"
                    :placeholder="$gettext('Width')"
                    :aria-label="$gettext('Width')"
                    @keydown.enter.prevent="applyImage"
                />
                <InputText
                    v-model="imageHeight"
                    class="image-popover-size"
                    type="number"
                    min="1"
                    size="small"
                    :placeholder="$gettext('Height')"
                    :aria-label="$gettext('Height')"
                    @keydown.enter.prevent="applyImage"
                />
            </div>
            <div class="image-popover-row">
                <Button
                    icon="fa fa-check"
                    severity="secondary"
                    size="small"
                    :text="true"
                    :title="$gettext('Apply image')"
                    :aria-label="$gettext('Apply image')"
                    @click="applyImage"
                />
                <Button
                    icon="fa fa-trash"
                    severity="secondary"
                    size="small"
                    :text="true"
                    :title="$gettext('Remove image')"
                    :aria-label="$gettext('Remove image')"
                    @click="removeImage"
                />
            </div>
        </div>
    </Popover>
</template>

<style scoped>
.image-popover {
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
    inline-size: 24rem;
}

.image-popover-row {
    display: flex;
    gap: 0.2rem;
}

.image-popover-size {
    flex: 1;
    inline-size: 0;
}
</style>
