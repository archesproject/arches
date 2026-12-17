<script setup lang="ts">
import { computed, ref } from "vue";

import { useGettext } from "vue3-gettext";

import Button from "openvue/button";
import Chip from "openvue/chip";

import type { ReferenceSelectSelectedValue } from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

const VIEW_ITEM_EVENT = "view-item" as const;
const REMOVE_EVENT = "remove" as const;
const CHIP_LIMIT = 5;

const { selectedValues, listItemIds, viewedItemId, isMultiValue } =
    defineProps<{
        selectedValues: ReferenceSelectSelectedValue[];
        listItemIds: Set<string>;
        viewedItemId: string | null;
        isMultiValue: boolean;
    }>();

const emit = defineEmits<{
    (event: typeof VIEW_ITEM_EVENT, listItemId: string): void;
    (event: typeof REMOVE_EVENT, listItemId: string): void;
}>();

const { $gettext } = useGettext();

const showAllChips = ref(false);

const visibleValues = computed(() => {
    if (showAllChips.value) {
        return selectedValues;
    }
    return selectedValues.slice(0, CHIP_LIMIT);
});
const heading = computed(() => {
    if (!isMultiValue) {
        return $gettext("Currently Selected in Form");
    }
    return $gettext("Currently Selected in Form (%{count})", {
        count: String(selectedValues.length),
    });
});
const toggleChipsLabel = computed(() => {
    if (showAllChips.value) {
        return $gettext("Show fewer");
    }
    return $gettext("+%{count} more", {
        count: String(selectedValues.length - CHIP_LIMIT),
    });
});
</script>

<template>
    <section
        class="selected-values"
        :aria-label="$gettext('Currently Selected')"
    >
        <div class="section-heading">{{ heading }}</div>
        <div
            v-if="selectedValues.length > 0"
            class="selected-value-list"
        >
            <Chip
                v-for="selectedValue in visibleValues"
                :key="selectedValue.id"
                class="selected-value-chip"
                :class="{
                    'not-in-list': !listItemIds.has(selectedValue.id),
                    viewed: selectedValue.id === viewedItemId,
                }"
            >
                <Button
                    v-if="listItemIds.has(selectedValue.id)"
                    class="chip-label"
                    variant="text"
                    :label="selectedValue.label"
                    @click="emit(VIEW_ITEM_EVENT, selectedValue.id)"
                />
                <span
                    v-else
                    class="chip-label"
                    :title="
                        $gettext(
                            'This value is no longer in the list. It may have been renamed or removed.',
                        )
                    "
                >
                    <i
                        class="pi pi-exclamation-triangle"
                        aria-hidden="true"
                    />
                    <span>{{ selectedValue.label }}</span>
                    <em>{{ $gettext("not in list") }}</em>
                </span>
                <Button
                    v-if="isMultiValue"
                    class="chip-remove"
                    variant="text"
                    icon="pi pi-times-circle"
                    :aria-label="
                        $gettext(
                            'Remove %{label}',
                            { label: selectedValue.label },
                            true,
                        )
                    "
                    @click="emit(REMOVE_EVENT, selectedValue.id)"
                />
            </Chip>
            <Button
                v-if="selectedValues.length > CHIP_LIMIT"
                variant="link"
                size="small"
                :label="toggleChipsLabel"
                @click="showAllChips = !showAllChips"
            />
        </div>
        <p
            v-else
            class="muted"
        >
            {{ $gettext("No value selected") }}
        </p>
    </section>
</template>

<style scoped>
.selected-values {
    padding-block: 1rem;
    padding-inline: 1.5rem;
    border-block-end: 0.1rem solid var(--p-content-border-color);
    background: var(--p-surface-50);
}

:global(.arches-dark .selected-values) {
    background: var(--p-surface-900);
}

.section-heading {
    margin-block-end: 0.25rem;
    color: var(--p-text-muted-color);
    font-size: 1.3rem;
    font-weight: 700;
    letter-spacing: 0.05rem;
    text-transform: uppercase;
}

.selected-value-list {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
}

.selected-value-chip {
    gap: 0.25rem;
    padding-inline: 0.6rem;
    border: 0.1rem solid
        color-mix(
            in srgb,
            var(--p-primary-color) 35%,
            var(--p-content-border-color)
        );
    background: var(--p-content-background);
    color: var(--p-text-color);
}

.selected-value-chip.viewed {
    border-color: var(--p-primary-color);
    box-shadow: 0 0 0 0.1rem var(--p-primary-color);
}

.selected-value-chip.not-in-list {
    border-color: var(--p-orange-400);
}

.chip-label {
    padding-block: 0.25rem;
    padding-inline: 0.6rem;
    color: inherit;
}

.not-in-list .chip-label {
    display: inline-flex;
    gap: 0.4rem;
    align-items: center;
    color: var(--p-orange-700);
    cursor: help;
}

:global(.arches-dark .selected-values .not-in-list .chip-label) {
    color: var(--p-orange-300);
}

.chip-remove {
    inline-size: auto;
    padding: 0.25rem;
    color: var(--p-text-muted-color);
}

.muted {
    margin: 0;
    color: var(--p-text-muted-color);
    font-style: italic;
}
</style>
