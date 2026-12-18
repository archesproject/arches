<script setup lang="ts">
import { computed, onMounted } from "vue";

import { useGettext } from "vue3-gettext";

import TextWidgetEditor from "@/arches_vue_components/widgets/TextWidget/components/TextWidgetEditor.vue";
import TextWidgetViewer from "@/arches_vue_components/widgets/TextWidget/components/TextWidgetViewer.vue";

import { EDIT, VIEW } from "@/arches_vue_components/widgets/constants.ts";
import { buildStringAliasedNodeData } from "@/arches_vue_components/datatypes/string/utils.ts";

import type {
    LanguageValue,
    StringAliasedNodeData,
} from "@/arches_vue_components/datatypes/string/types.ts";
import type { TextWidgetProps } from "@/arches_vue_components/widgets/TextWidget/types.ts";

const { aliasedNodeData, value, mode } = defineProps<TextWidgetProps>();

const emit = defineEmits<{
    "update:value": [updatedValue: Record<string, LanguageValue> | null];
    "update:aliasedNodeData": [updatedValue: StringAliasedNodeData];
    "update:selectedLanguage": [languageCode: string];
    initialized: [updatedValue: StringAliasedNodeData];
    ready: [];
}>();

const gettext = useGettext();
const resolvedAliasedNodeData = computed(
    () =>
        aliasedNodeData ??
        buildStringAliasedNodeData(value ?? null, gettext.current),
);

onMounted(() => {
    emit("initialized", resolvedAliasedNodeData.value);
    if (mode === VIEW) {
        emit("ready");
    }
});

function onUpdateAliasedNodeData(
    updatedAliasedNodeData: StringAliasedNodeData,
) {
    emit("update:aliasedNodeData", updatedAliasedNodeData);
    emit("update:value", updatedAliasedNodeData.node_value);
}
</script>

<template>
    <TextWidgetEditor
        v-if="mode === EDIT"
        :card-x-node-x-widget-data="cardXNodeXWidgetData"
        :aliased-node-data="resolvedAliasedNodeData"
        :render-context="renderContext"
        @update:aliased-node-data="onUpdateAliasedNodeData"
        @update:selected-language="emit('update:selectedLanguage', $event)"
        @ready="emit('ready')"
    />
    <TextWidgetViewer
        v-if="mode === VIEW"
        :aliased-node-data="resolvedAliasedNodeData"
    />
</template>
