<script setup lang="ts">
import { computed, ref, useId, useTemplateRef } from "vue";

import Menu from "openvue/menu";

import ToolbarButton from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/components/ToolbarButton.vue";

import { MAXIMISED_Z_INDEX } from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/constants.ts";

import type {
    ToolbarItemState,
    ToolbarOption,
} from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/types.ts";

const SELECT_EVENT = "select" as const;

const {
    label,
    icon = undefined,
    options,
    state,
} = defineProps<{
    label: string;
    // without an icon, the button shows the label
    icon?: string;
    options: ToolbarOption[];
    state: Record<string, ToolbarItemState>;
}>();

const emit = defineEmits<{
    (event: typeof SELECT_EVENT, name: string): void;
}>();

defineOptions({ inheritAttrs: false });

const menu = useTemplateRef<InstanceType<typeof Menu>>("menu");
const menuId = useId();
const isOpen = ref(false);

const menuItems = computed(() =>
    options.map((option) => ({
        label: option.label,
        disabled: state[option.name].isDisabled,
        class: {
            "rich-text-editor-menu-item-active": state[option.name].isActive,
        },
        command: () => emit(SELECT_EVENT, option.name),
    })),
);
</script>

<template>
    <ToolbarButton
        :label="label"
        :icon="icon"
        tabindex="-1"
        aria-haspopup="true"
        :aria-controls="menuId"
        :aria-expanded="isOpen"
        @click="menu!.toggle($event)"
    >
        <template v-if="!icon">{{ label }}</template>
        <i
            class="fa fa-caret-down"
            aria-hidden="true"
        />
    </ToolbarButton>
    <Menu
        :id="menuId"
        ref="menu"
        class="rich-text-editor-menu"
        :base-z-index="MAXIMISED_Z_INDEX"
        :model="menuItems"
        :popup="true"
        @show="isOpen = true"
        @hide="isOpen = false"
    />
</template>

<style>
.rich-text-editor-menu-item-active .p-menu-item-label {
    color: var(--p-primary-color);
    font-weight: 600;
}
</style>
