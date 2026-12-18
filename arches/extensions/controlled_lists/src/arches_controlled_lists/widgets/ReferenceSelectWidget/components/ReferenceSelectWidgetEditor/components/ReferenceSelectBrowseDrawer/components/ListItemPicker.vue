<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { useGettext } from "vue3-gettext";

import Select from "openvue/select";
import ToggleSwitch from "openvue/toggleswitch";

import { HIDDEN_LABEL } from "@/arches_controlled_lists/constants.ts";
import { matchesLanguage } from "@/arches_controlled_lists/datatypes/reference-select/utils.ts";

import type {
    ReferenceSelectBrowseOption,
    ReferenceSelectLabel,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

const UPDATE_VIEWED_ITEM_ID_EVENT = "update:viewedItemId" as const;
const CLOSE_EVENT = "close" as const;
const VIRTUAL_SCROLL_THRESHOLD = 200;
const OPTION_HEIGHT_PIXELS = 30;
const TWO_LINE_OPTION_HEIGHT_PIXELS = 48;
const DEPTH_INDENT_REM = 1.25;

const {
    options,
    viewedItemId,
    selectedIds,
    isMultiValue,
    preferredLanguageCode,
} = defineProps<{
    options: ReferenceSelectBrowseOption[];
    viewedItemId: string | null;
    selectedIds: string[];
    isMultiValue: boolean;
    preferredLanguageCode: string;
}>();

const emit = defineEmits<{
    (event: typeof UPDATE_VIEWED_ITEM_ID_EVENT, listItemId: string): void;
    (event: typeof CLOSE_EVENT): void;
}>();

const { $gettext } = useGettext();

const filterText = ref("");
const isListOpen = ref(false);
const showSelectedOnly = ref(false);

const visibleOptions = computed(() => {
    if (!showSelectedOnly.value) {
        return options;
    }
    return options.filter((option) => selectedIds.includes(option.id));
});
const viewedOption = computed(() =>
    options.find((option) => option.id === viewedItemId),
);
const isViewedSelected = computed(
    () => viewedItemId !== null && selectedIds.includes(viewedItemId),
);
const searchQuery = computed(() => foldForSearch(filterText.value));
const isFlatList = computed(
    () => showSelectedOnly.value || filterText.value !== "",
);
const isVirtualScrolling = computed(
    () => visibleOptions.value.length > VIRTUAL_SCROLL_THRESHOLD,
);
const optionHeight = computed(() =>
    isFlatList.value ? TWO_LINE_OPTION_HEIGHT_PIXELS : OPTION_HEIGHT_PIXELS,
);
const virtualScrollerOptions = computed(() => {
    if (!isVirtualScrolling.value) {
        return undefined;
    }
    return { itemSize: optionHeight.value };
});
const optionPassThrough = computed(() => {
    if (!isVirtualScrolling.value) {
        return {};
    }
    return {
        style: {
            boxSizing: "border-box",
            blockSize: `${optionHeight.value}px`,
        },
    };
});
const matchedLabels = computed(() => {
    const matches = new Map<string, ReferenceSelectLabel>();
    if (searchQuery.value === "") {
        return matches;
    }
    for (const option of visibleOptions.value) {
        if (foldForSearch(option.label).includes(searchQuery.value)) {
            continue;
        }
        const candidates = option.labels.filter(
            (label) =>
                label.valuetype_id !== HIDDEN_LABEL &&
                foldForSearch(label.value).includes(searchQuery.value),
        );
        const matchedLabel =
            candidates.find((candidate) =>
                matchesLanguage(candidate.language_id, preferredLanguageCode),
            ) ?? candidates[0];
        if (matchedLabel) {
            matches.set(option.id, matchedLabel);
        }
    }
    return matches;
});

watch(
    () => selectedIds.length,
    (selectedCount) => {
        if (selectedCount === 0) {
            showSelectedOnly.value = false;
        }
    },
);

function foldForSearch(text: string): string {
    return text
        .normalize("NFD")
        .replace(/\p{Mn}/gu, "")
        .toLocaleLowerCase();
}

function highlightParts(text: string): { text: string; isMatch: boolean }[] {
    const foldedText = foldForSearch(text);
    const matchStart = foldedText.indexOf(searchQuery.value);
    if (
        searchQuery.value === "" ||
        matchStart < 0 ||
        foldedText.length !== text.length
    ) {
        return [{ text, isMatch: false }];
    }
    const matchEnd = matchStart + searchQuery.value.length;
    return [
        { text: text.slice(0, matchStart), isMatch: false },
        { text: text.slice(matchStart, matchEnd), isMatch: true },
        { text: text.slice(matchEnd), isMatch: false },
    ].filter((part) => part.text !== "");
}

function matchedLabelValue(option: ReferenceSelectBrowseOption): string {
    return matchedLabels.value.get(option.id)?.value ?? "";
}

function matchedLabelLanguage(
    option: ReferenceSelectBrowseOption,
): string | null {
    const matchedLabel = matchedLabels.value.get(option.id);
    if (
        !matchedLabel ||
        matchesLanguage(matchedLabel.language_id, preferredLanguageCode)
    ) {
        return null;
    }
    return matchedLabel.language_id;
}

function optionIndent(option: ReferenceSelectBrowseOption): string {
    if (isFlatList.value) {
        return "0";
    }
    return `${option.depth * DEPTH_INDENT_REM}rem`;
}

function showsOptionDetail(option: ReferenceSelectBrowseOption): boolean {
    return (
        isFlatList.value &&
        (isVirtualScrolling.value ||
            option.path.length > 0 ||
            matchedLabels.value.has(option.id))
    );
}

function onListHide(): void {
    isListOpen.value = false;
    filterText.value = "";
}

function onEscape(): void {
    if (!isListOpen.value) {
        emit(CLOSE_EVENT);
    }
}
</script>

<template>
    <div class="list-item-picker">
        <!-- Select stops every Escape, even with its list closed. -->
        <div @keydown.capture.escape="onEscape">
            <Select
                option-label="label"
                option-value="id"
                :options="visibleOptions"
                :model-value="viewedItemId"
                :filter="true"
                :filter-fields="['label', 'searchText']"
                :filter-placeholder="$gettext('Search labels')"
                :reset-filter-on-hide="true"
                :fluid="true"
                :virtual-scroller-options="virtualScrollerOptions"
                :pt="{ option: optionPassThrough }"
                :aria-label="$gettext('Browse list items')"
                @update:model-value="emit(UPDATE_VIEWED_ITEM_ID_EVENT, $event)"
                @filter="filterText = $event.value"
                @show="isListOpen = true"
                @hide="onListHide"
            >
                <template #value>
                    <span class="picker-value">
                        {{ viewedOption?.label }}
                    </span>
                    <i
                        v-if="isViewedSelected"
                        class="pi pi-check selected-check"
                        :aria-label="$gettext('Currently selected')"
                    />
                </template>
                <template #option="{ option }">
                    <span
                        class="picker-option"
                        :class="{ 'two-line': showsOptionDetail(option) }"
                        :style="{ paddingInlineStart: optionIndent(option) }"
                    >
                        <span class="picker-option-label">
                            <template
                                v-for="(part, index) in highlightParts(
                                    option.label,
                                )"
                                :key="index"
                            >
                                <mark v-if="part.isMatch">{{ part.text }}</mark>
                                <span v-else>{{ part.text }}</span>
                            </template>
                        </span>
                        <span
                            v-if="showsOptionDetail(option)"
                            class="picker-option-detail"
                        >
                            <span
                                v-if="option.path.length > 0"
                                class="picker-option-path"
                            >
                                {{ option.path.join(" › ") }}
                            </span>
                            <span
                                v-if="matchedLabels.has(option.id)"
                                class="picker-option-match"
                            >
                                <span class="match-prefix">
                                    {{ $gettext("Also called:") }}
                                </span>
                                <template
                                    v-for="(part, index) in highlightParts(
                                        matchedLabelValue(option),
                                    )"
                                    :key="index"
                                >
                                    <mark v-if="part.isMatch">{{
                                        part.text
                                    }}</mark>
                                    <span v-else>{{ part.text }}</span>
                                </template>
                                <abbr
                                    v-if="matchedLabelLanguage(option)"
                                    class="match-language"
                                >
                                    ({{ matchedLabelLanguage(option) }})
                                </abbr>
                            </span>
                        </span>
                    </span>
                    <i
                        v-if="selectedIds.includes(option.id)"
                        class="pi pi-check selected-check"
                        :aria-label="$gettext('Currently selected')"
                    />
                </template>
            </Select>
        </div>
        <label
            v-if="isMultiValue"
            class="selected-only-toggle"
        >
            <ToggleSwitch
                v-model="showSelectedOnly"
                :disabled="selectedIds.length === 0"
            />
            <span>
                {{
                    $gettext("Show only selected values (%{count})", {
                        count: String(selectedIds.length),
                    })
                }}
            </span>
        </label>
    </div>
</template>

<style scoped>
.list-item-picker {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
}

.picker-value {
    flex: 1;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.picker-option {
    display: flex;
    flex: 1;
    gap: 0.75rem;
    align-items: baseline;
    min-inline-size: 0;
    white-space: nowrap;
}

.picker-option.two-line {
    flex-direction: column;
    align-items: stretch;
    gap: 0.1rem;
}

.picker-option-detail {
    display: flex;
    gap: 0.75rem;
    min-block-size: 1.5rem;
    color: var(--p-text-muted-color);
    font-size: 1.1rem;
}

.picker-option-label,
.picker-option-path,
.picker-option-match {
    overflow: hidden;
    text-overflow: ellipsis;
}

.picker-option-match {
    flex-shrink: 0;
    max-inline-size: 100%;
}

.match-prefix {
    margin-inline-end: 0.3rem;
}

.match-language {
    margin-inline-start: 0.3rem;
    text-decoration: none;
}

.picker-option mark {
    border-radius: 0.2rem;
    background: var(--p-yellow-200);
    color: inherit;
}

:global(.arches-dark .picker-option mark) {
    background: color-mix(in srgb, var(--p-yellow-300) 35%, transparent);
}

.selected-check {
    margin-inline-start: 0.5rem;
    color: var(--p-primary-color);
}

.selected-only-toggle {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    font-size: 1.2rem;
    font-weight: 400;
    cursor: pointer;
}
</style>
