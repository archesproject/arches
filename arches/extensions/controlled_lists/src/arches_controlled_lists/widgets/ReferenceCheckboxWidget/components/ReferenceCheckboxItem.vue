<script setup lang="ts">
import { computed } from "vue";

import Checkbox from "openvue/checkbox";
import RadioButton from "openvue/radiobutton";

import type { ReferenceSelectTreeNode } from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

const { choice, inputIdPrefix, isMultiValue } = defineProps<{
    choice: ReferenceSelectTreeNode;
    inputIdPrefix: string;
    isMultiValue: boolean;
}>();

const inputId = computed(() => `${inputIdPrefix}-${choice.key}`);
</script>

<template>
    <div class="reference-checkbox-item">
        <span
            v-if="choice.data.guide"
            class="reference-checkbox-guide"
        >
            {{ choice.label }}
        </span>
        <div
            v-else
            class="reference-checkbox-control"
        >
            <Checkbox
                v-if="isMultiValue"
                :input-id="inputId"
                :value="choice.key"
            />
            <RadioButton
                v-else
                :input-id="inputId"
                :value="choice.key"
            />
            <label :for="inputId">{{ choice.label }}</label>
        </div>
        <div
            v-if="choice.children.length > 0"
            class="reference-checkbox-children"
        >
            <ReferenceCheckboxItem
                v-for="child in choice.children"
                :key="child.key"
                :choice="child"
                :input-id-prefix="inputIdPrefix"
                :is-multi-value="isMultiValue"
            />
        </div>
    </div>
</template>

<style scoped>
.reference-checkbox-item {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
}

.reference-checkbox-guide {
    font-weight: 600;
    color: var(--p-text-muted-color);
}

.reference-checkbox-control {
    display: flex;
    align-items: center;
    gap: 0.5rem;
}

.reference-checkbox-children {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    padding-inline-start: 2rem;
}

label {
    all: unset;
}
</style>
