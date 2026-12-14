<script setup lang="ts">
import { computed, ref, watch } from "vue";

import { useGettext } from "vue3-gettext";

import Button from "openvue/button";
import Chip from "openvue/chip";
import Drawer from "openvue/drawer";
import Message from "openvue/message";
import Select from "openvue/select";
import ToggleSwitch from "openvue/toggleswitch";

import {
    HIDDEN_LABEL,
    METADATA_CHOICES,
    NOTE_CHOICES,
} from "@/arches_controlled_lists/constants.ts";
import { useReferenceSelectOptionsStore } from "@/arches_controlled_lists/stores/useReferenceSelectOptionsStore.ts";
import { getItemLabel } from "@/arches_controlled_lists/utils.ts";
import {
    flattenBrowseOptions,
    getImageMetadata,
    getItemAltLabels,
    getItemNotes,
    isLocalListItemUri,
    matchesLanguage,
} from "@/arches_controlled_lists/datatypes/reference-select/utils.ts";

import type {
    ReferenceSelectBrowseOption,
    ReferenceSelectItemDetails,
    ReferenceSelectLabel,
    ReferenceSelectTreeNode,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

export interface BrowseDrawerSelectedValue {
    id: string;
    label: string;
}

const UPDATE_VISIBLE_EVENT = "update:visible" as const;

// Above this many items the dropdown only renders the rows in view, which
// needs every row to be the same height (in px).
const VIRTUAL_SCROLL_THRESHOLD = 200;
const OPTION_HEIGHT = 30;
const TWO_LINE_OPTION_HEIGHT = 48;
// Selected values shown before the rest collapse into "+N more".
const CHIP_LIMIT = 5;
// Items kept in the "Recently viewed" links.
const RECENT_LIMIT = 6;

const {
    visible,
    fieldLabel,
    options,
    selectedValues,
    isMultiValue,
    preferredLanguageCode,
    systemLanguageCode,
} = defineProps<{
    visible: boolean;
    fieldLabel: string;
    options: ReferenceSelectTreeNode[];
    // Values in the field, in field order.
    selectedValues: BrowseDrawerSelectedValue[];
    isMultiValue: boolean;
    preferredLanguageCode: string;
    systemLanguageCode: string;
}>();

const emit = defineEmits<{
    (event: typeof UPDATE_VISIBLE_EVENT, value: boolean): void;
    // Single-value fields: replace the value with this item.
    (event: "use", listItemId: string): void;
    // Multi-value fields: append this item / remove it.
    (event: "add", listItemId: string): void;
    (event: "remove", listItemId: string): void;
    (event: "clear"): void;
}>();

const { $gettext, $ngettext } = useGettext();
const referenceSelectOptionsStore = useReferenceSelectOptionsStore();

const noteTypeLabels: Record<string, string> = {
    [NOTE_CHOICES.scope]: $gettext("Scope note"),
    [NOTE_CHOICES.definition]: $gettext("Definition"),
    [NOTE_CHOICES.example]: $gettext("Example"),
    [NOTE_CHOICES.history]: $gettext("History note"),
    [NOTE_CHOICES.editorial]: $gettext("Editorial note"),
    [NOTE_CHOICES.change]: $gettext("Change note"),
    [NOTE_CHOICES.note]: $gettext("Note"),
    [NOTE_CHOICES.description]: $gettext("Description"),
};

const focusedId = ref<string | null>(null);
// Items viewed since the drawer opened, in the order first viewed.
const recentIds = ref<string[]>([]);
const showSelectedOnly = ref(false);
const filterText = ref("");
const showAllChips = ref(false);
const isPickerOpen = ref(false);

const details = ref<ReferenceSelectItemDetails | null>(null);
const isLoadingDetails = ref(false);
const detailsError = ref<string | null>(null);

const browseOptions = computed(() => flattenBrowseOptions(options));
const optionsById = computed(
    () => new Map(browseOptions.value.map((option) => [option.id, option])),
);
const selectedIds = computed(() =>
    selectedValues
        .map((value) => value.id)
        .filter((id) => optionsById.value.has(id)),
);

const visibleOptions = computed(() =>
    showSelectedOnly.value
        ? browseOptions.value.filter((option) =>
              selectedIds.value.includes(option.id),
          )
        : browseOptions.value,
);
// While filtering, rows are listed without indents and get a second line
// for their parents and, when it explains the match, another of their labels.
const isFlatList = computed(
    () => showSelectedOnly.value || filterText.value.trim() !== "",
);
const searchQuery = computed(() => filterText.value.trim().toLowerCase());

// Every label of each item, from the dropdown's own options.
const labelsById = computed(() => {
    const labels = new Map<string, ReferenceSelectLabel[]>();
    const walk = (nodes: ReferenceSelectTreeNode[]) =>
        nodes.forEach((node) => {
            labels.set(node.key, node.data?.list_item_values ?? []);
            walk(node.children ?? []);
        });
    walk(options);
    return labels;
});

// For items that matched the search on a label other than the one shown:
// that label, and its language when it isn't the current one. Hidden labels
// are for searching only, so they are never shown.
const matchedLabels = computed(() => {
    const matches = new Map<
        string,
        { value: string; languageCode: string | null }
    >();
    const query = searchQuery.value;
    if (!query) {
        return matches;
    }
    for (const option of visibleOptions.value) {
        if (option.label.toLowerCase().includes(query)) {
            continue;
        }
        // Prefer a label in the current language over one in another.
        const candidates = (labelsById.value.get(option.id) ?? []).filter(
            (candidate) =>
                candidate.valuetype_id !== HIDDEN_LABEL &&
                candidate.value.toLowerCase().includes(query),
        );
        const label =
            candidates.find((candidate) =>
                matchesLanguage(candidate.language_id, preferredLanguageCode),
            ) ?? candidates[0];
        if (label) {
            matches.set(option.id, {
                value: label.value,
                languageCode: matchesLanguage(
                    label.language_id,
                    preferredLanguageCode,
                )
                    ? null
                    : label.language_id,
            });
        }
    }
    return matches;
});

const optionHeight = computed(() =>
    isFlatList.value ? TWO_LINE_OPTION_HEIGHT : OPTION_HEIGHT,
);
const isVirtualScrolling = computed(
    () => visibleOptions.value.length > VIRTUAL_SCROLL_THRESHOLD,
);

// Long lists only render the rows in view, which needs every row the same
// height. The search input uses the standard 0.2rem corner radius. The
// overlay class lets the styles below reach the teleported option list.
const pickerPassThrough = computed(() => ({
    overlay: { class: "browse-drawer-picker-overlay" },
    pcFilter: { root: { style: { borderRadius: "0.2rem" } } },
    ...(isVirtualScrolling.value && {
        option: {
            style: {
                boxSizing: "border-box",
                blockSize: `${optionHeight.value}px`,
            },
        },
    }),
}));

const visibleChips = computed(() =>
    showAllChips.value ? selectedValues : selectedValues.slice(0, CHIP_LIMIT),
);

const focusedOption = computed(() =>
    focusedId.value ? optionsById.value.get(focusedId.value) ?? null : null,
);
const isFocusedSelected = computed(
    () => !!focusedId.value && selectedIds.value.includes(focusedId.value),
);
const narrowerOptions = computed(() =>
    browseOptions.value.filter((option) => option.parentId === focusedId.value),
);

const itemView = computed(() => {
    if (!details.value) {
        return null;
    }
    const { item, ancestors } = details.value;
    return {
        prefLabel: getItemLabel(item, preferredLanguageCode, systemLanguageCode)
            .value,
        breadcrumbs: ancestors.map(
            (ancestor) =>
                getItemLabel(
                    ancestor,
                    preferredLanguageCode,
                    systemLanguageCode,
                ).value,
        ),
        altLabels: getItemAltLabels(item, preferredLanguageCode),
        notes: getItemNotes(item, preferredLanguageCode),
        images: item.images.map((image) => ({
            id: image.id,
            url: image.url,
            title: getImageMetadata(
                image,
                METADATA_CHOICES.title,
                preferredLanguageCode,
            ),
            altText: getImageMetadata(
                image,
                METADATA_CHOICES.alternativeText,
                preferredLanguageCode,
            ),
            attribution: getImageMetadata(
                image,
                METADATA_CHOICES.attribution,
                preferredLanguageCode,
            ),
        })),
        uri: item.uri,
        uriHost: hostOf(item.uri),
        isLocalUri: isLocalListItemUri(item.uri),
    };
});

// Nothing left to show once the field is empty, so turn the filter off.
watch(selectedIds, (ids) => {
    if (!ids.length) {
        showSelectedOnly.value = false;
    }
});

// Registered before the `visible` watcher, which can set focusedId while
// the component is being set up.
watch(focusedId, async (itemId) => {
    recordView(itemId);
    details.value = null;
    detailsError.value = null;
    if (!itemId) {
        return;
    }
    isLoadingDetails.value = true;
    try {
        const fetched =
            await referenceSelectOptionsStore.fetchItemDetails(itemId);
        if (focusedId.value === itemId) {
            details.value = fetched;
        }
    } catch (error) {
        if (focusedId.value === itemId) {
            detailsError.value = (error as Error).message;
        }
    } finally {
        if (focusedId.value === itemId) {
            isLoadingDetails.value = false;
        }
    }
});

// Open on the first value in the field, or the first item in the list.
watch(
    () => visible,
    (isVisible) => {
        if (!isVisible) {
            return;
        }
        showSelectedOnly.value = false;
        showAllChips.value = false;
        filterText.value = "";
        recentIds.value = [];
        focusedId.value =
            selectedIds.value[0] ?? browseOptions.value[0]?.id ?? null;
        // Reopening on the same item doesn't trigger the focusedId watcher.
        recordView(focusedId.value);
    },
    { immediate: true },
);

const recentOptions = computed(() =>
    recentIds.value
        .map((id) => optionsById.value.get(id))
        .filter((option) => option !== undefined),
);

// Keeps first-viewed order so links don't move while toggling between items.
// Over the limit, the oldest item other than the current one is dropped.
function recordView(itemId: string | null): void {
    if (!itemId || !optionsById.value.has(itemId)) {
        return;
    }
    if (recentIds.value.includes(itemId)) {
        return;
    }
    const next = [...recentIds.value, itemId];
    while (next.length > RECENT_LIMIT) {
        next.splice(
            next.findIndex((id) => id !== itemId),
            1,
        );
    }
    recentIds.value = next;
}

function hostOf(uri: string): string {
    try {
        return new URL(uri).host;
    } catch {
        return uri;
    }
}

// Splits text around the search term so the matching part can be highlighted.
function highlightParts(text: string): { text: string; isMatch: boolean }[] {
    const query = searchQuery.value;
    const index = query ? text.toLowerCase().indexOf(query) : -1;
    if (index < 0) {
        return [{ text, isMatch: false }];
    }
    return [
        { text: text.slice(0, index), isMatch: false },
        { text: text.slice(index, index + query.length), isMatch: true },
        { text: text.slice(index + query.length), isMatch: false },
    ].filter((part) => part.text);
}

function optionIndent(option: ReferenceSelectBrowseOption): string {
    return isFlatList.value ? "0" : `${option.depth * 1.25}rem`;
}

// While searching, a row gets a second line for its parents or the label that
// matched. Long lists give every row one, even when empty, so all rows are the
// same height; other lists only add it when there is something to show.
function showsOptionDetail(option: ReferenceSelectBrowseOption): boolean {
    return (
        isFlatList.value &&
        (isVirtualScrolling.value ||
            option.path.length > 0 ||
            matchedLabels.value.has(option.id))
    );
}

function onSelectFocus(value: string | null): void {
    if (value) {
        focusedId.value = value;
    }
}

function useFocused(): void {
    if (!focusedId.value) {
        return;
    }
    emit("use", focusedId.value);
}

function toggleFocused(): void {
    if (!focusedId.value) {
        return;
    }
    if (isFocusedSelected.value) {
        emit("remove", focusedId.value);
    } else {
        emit("add", focusedId.value);
    }
}

// A value can be removed from its chip only while the drawer shows that value.
// A value no longer in the list can't be shown, so its chip can always remove it.
function canRemoveChip(value: BrowseDrawerSelectedValue): boolean {
    return value.id === focusedId.value || !optionsById.value.has(value.id);
}

function removeValue(value: BrowseDrawerSelectedValue): void {
    emit("remove", value.id);
}

function clearValues(): void {
    emit("clear");
}

// Select keeps its own copy of the search text, so clear it through the input
// as typing would, then put focus back in the input.
function clearFilter(event: MouseEvent): void {
    const input = (event.currentTarget as HTMLElement)
        .closest(".p-iconfield")
        ?.querySelector("input");
    if (!input) {
        return;
    }
    input.value = "";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.focus();
}

// Escape closes the dropdown's list first, then the drawer.
function onPickerEscape(): void {
    if (!isPickerOpen.value) {
        emit(UPDATE_VISIBLE_EVENT, false);
    }
}

function handleUpdateVisible(nextVisible: boolean): void {
    emit(UPDATE_VISIBLE_EVENT, nextVisible);
}
</script>

<template>
    <Drawer
        position="right"
        style="block-size: 100%; inline-size: 30%; min-inline-size: 32rem"
        :visible="visible"
        :modal="true"
        :dismissable="true"
        :pt="{
            header: {
                class: 'browse-drawer-header',
                style: {
                    borderBlockEnd:
                        '0.1rem solid var(--p-content-border-color)',
                    alignItems: 'flex-start',
                },
            },
            content: {
                style: {
                    display: 'flex',
                    flexDirection: 'column',
                    padding: '0',
                },
            },
        }"
        @update:visible="handleUpdateVisible"
    >
        <template #header>
            <div class="drawer-header">
                <h4 class="drawer-title">{{ fieldLabel }}</h4>
                <div class="list-summary">
                    <span v-if="details">{{ details.listName }}</span>
                    <span>
                        {{
                            $ngettext(
                                "%{count} item",
                                "%{count} items",
                                browseOptions.length,
                                { count: String(browseOptions.length) },
                            )
                        }}
                    </span>
                    <span
                        v-if="isMultiValue"
                        class="multi-value-badge"
                    >
                        {{ $gettext("Multi-value") }}
                    </span>
                </div>
                <!-- Select stops every Escape, even with its list closed, so the
                     drawer would never see it. Close the drawer from here instead. -->
                <div @keydown.capture.escape="onPickerEscape">
                    <Select
                        class="item-picker"
                        option-label="label"
                        option-value="id"
                        :options="visibleOptions"
                        :model-value="focusedId"
                        :filter="true"
                        :filter-fields="['label', 'searchText']"
                        :filter-placeholder="$gettext('Search labels')"
                        :reset-filter-on-hide="true"
                        :fluid="true"
                        :empty-message="
                            showSelectedOnly
                                ? $gettext(
                                      'No values are selected in this field.',
                                  )
                                : undefined
                        "
                        :virtual-scroller-options="
                            isVirtualScrolling
                                ? { itemSize: optionHeight }
                                : undefined
                        "
                        :pt="pickerPassThrough"
                        :aria-label="$gettext('Browse list items')"
                        @update:model-value="onSelectFocus"
                        @filter="filterText = $event.value"
                        @show="isPickerOpen = true"
                        @hide="isPickerOpen = false"
                    >
                        <template #filtericon>
                            <button
                                v-if="filterText"
                                type="button"
                                class="filter-clear"
                                :aria-label="$gettext('Clear search')"
                                @click="clearFilter"
                            >
                                <i
                                    class="pi pi-times"
                                    aria-hidden="true"
                                />
                            </button>
                            <i
                                v-else
                                class="pi pi-search"
                                aria-hidden="true"
                            />
                        </template>
                        <template #value>
                            <span class="picker-value">
                                {{ focusedOption?.label ?? "" }}
                            </span>
                            <i
                                v-if="isFocusedSelected"
                                class="pi pi-check selected-check"
                                :aria-label="$gettext('Currently selected')"
                            />
                        </template>
                        <template #option="{ option }">
                            <span
                                class="picker-option"
                                :class="{
                                    'two-line': showsOptionDetail(option),
                                }"
                                :style="{
                                    paddingInlineStart: optionIndent(option),
                                }"
                            >
                                <span class="picker-option-label">
                                    <template
                                        v-for="(part, index) in highlightParts(
                                            option.label,
                                        )"
                                        :key="index"
                                    >
                                        <mark v-if="part.isMatch">{{
                                            part.text
                                        }}</mark>
                                        <template v-else>{{
                                            part.text
                                        }}</template>
                                    </template>
                                </span>
                                <span
                                    v-if="showsOptionDetail(option)"
                                    class="picker-option-detail"
                                >
                                    <span
                                        v-if="option.path.length"
                                        class="picker-option-path"
                                    >
                                        {{ option.path.join(" › ") }}
                                    </span>
                                    <span
                                        v-if="matchedLabels.has(option.id)"
                                        class="picker-option-match"
                                    >
                                        {{ $gettext("Also called:") }}
                                        <template
                                            v-for="(
                                                part, index
                                            ) in highlightParts(
                                                matchedLabels.get(option.id)!
                                                    .value,
                                            )"
                                            :key="index"
                                        >
                                            <mark v-if="part.isMatch">{{
                                                part.text
                                            }}</mark>
                                            <template v-else>{{
                                                part.text
                                            }}</template>
                                        </template>
                                        <abbr
                                            v-if="
                                                matchedLabels.get(option.id)!
                                                    .languageCode
                                            "
                                            class="picker-option-language"
                                        >
                                            ({{
                                                matchedLabels.get(option.id)!
                                                    .languageCode
                                            }})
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
                <!-- Outside the dropdown so its state shows while the list is
                     closed, and it is reachable with Tab like any control. -->
                <label
                    v-if="isMultiValue"
                    class="selected-only-toggle"
                >
                    <ToggleSwitch
                        v-model="showSelectedOnly"
                        :disabled="!selectedIds.length"
                    />
                    {{
                        $gettext("Show only selected values (%{count})", {
                            count: String(selectedIds.length),
                        })
                    }}
                </label>
                <nav
                    v-if="recentOptions.length > 1"
                    class="recently-viewed"
                    :aria-label="$gettext('Recently viewed items')"
                >
                    <span class="recently-viewed-label">
                        {{ $gettext("Recently viewed:") }}
                    </span>
                    <template
                        v-for="(option, index) in recentOptions"
                        :key="option.id"
                    >
                        <span
                            v-if="index > 0"
                            class="recently-viewed-separator"
                            aria-hidden="true"
                            >·</span
                        >
                        <span
                            v-if="option.id === focusedId"
                            class="recently-viewed-current"
                            aria-current="true"
                        >
                            {{ option.label }}
                        </span>
                        <button
                            v-else
                            type="button"
                            class="recently-viewed-link"
                            @click="focusedId = option.id"
                        >
                            {{ option.label }}
                        </button>
                    </template>
                </nav>
            </div>
        </template>

        <section
            class="current-values"
            :aria-label="$gettext('Currently Selected')"
        >
            <div class="section-heading">
                {{ $gettext("Currently Selected in Form") }}
                <template v-if="isMultiValue">
                    ({{ selectedValues.length }})
                </template>
            </div>
            <div
                v-if="selectedValues.length"
                class="current-value-list"
            >
                <Chip
                    v-for="value in visibleChips"
                    :key="value.id"
                    :class="{
                        'not-in-list': !optionsById.has(value.id),
                        focused: value.id === focusedId,
                    }"
                    :removable="isMultiValue"
                    @remove="removeValue(value)"
                >
                    <button
                        v-if="optionsById.has(value.id)"
                        type="button"
                        class="chip-label"
                        @click="focusedId = value.id"
                    >
                        {{ value.label }}
                    </button>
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
                        {{ value.label }}
                        <em>{{ $gettext("not in list") }}</em>
                    </span>
                    <template #removeicon="{ removeCallback }">
                        <button
                            type="button"
                            class="chip-remove"
                            :class="{ inactive: !canRemoveChip(value) }"
                            :disabled="!canRemoveChip(value)"
                            :aria-label="
                                $gettext('Remove %{label}', {
                                    label: value.label,
                                })
                            "
                            @click="removeCallback"
                        >
                            <i
                                class="pi pi-times-circle"
                                aria-hidden="true"
                            />
                        </button>
                    </template>
                </Chip>
                <Button
                    v-if="selectedValues.length > CHIP_LIMIT"
                    variant="link"
                    size="small"
                    :label="
                        showAllChips
                            ? $gettext('Show fewer')
                            : $gettext('+%{count} more', {
                                  count: String(
                                      selectedValues.length - CHIP_LIMIT,
                                  ),
                              })
                    "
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

        <section
            class="item-details"
            :aria-busy="isLoadingDetails"
        >
            <p
                v-if="isLoadingDetails"
                class="muted"
            >
                {{ $gettext("Loading…") }}
            </p>
            <Message
                v-else-if="detailsError"
                severity="error"
            >
                {{ $gettext("This item's details could not be loaded.") }}
            </Message>
            <template v-else-if="itemView">
                <div class="section-heading">
                    {{ $gettext("Reviewing Item") }}
                </div>
                <nav
                    v-if="itemView.breadcrumbs.length"
                    class="breadcrumbs"
                    :aria-label="$gettext('Broader items')"
                >
                    <template
                        v-for="(crumb, index) in itemView.breadcrumbs"
                        :key="index"
                    >
                        <span>{{ crumb }}</span>
                        <i
                            class="pi pi-angle-right"
                            aria-hidden="true"
                        />
                    </template>
                </nav>
                <h5 class="item-title">{{ itemView.prefLabel }}</h5>

                <dl
                    v-if="itemView.altLabels.length"
                    class="label-list"
                >
                    <dt>{{ $gettext("Alternate labels") }}</dt>
                    <dd>
                        <span
                            v-for="label in itemView.altLabels"
                            :key="label.id"
                            class="label-tag"
                        >
                            {{ label.value }}
                        </span>
                    </dd>
                </dl>

                <div class="detail-block notes">
                    <div
                        v-for="note in itemView.notes"
                        :key="note.id"
                        class="note"
                    >
                        <div class="section-heading">
                            {{
                                noteTypeLabels[note.valuetype_id] ??
                                note.valuetype_id
                            }}
                        </div>
                        <p>{{ note.value }}</p>
                    </div>
                    <p
                        v-if="!itemView.notes.length"
                        class="muted"
                    >
                        {{
                            $gettext(
                                "No scope note or definition is recorded for this item in the current language.",
                            )
                        }}
                    </p>
                </div>

                <div class="detail-block">
                    <div class="section-heading">{{ $gettext("Images") }}</div>
                    <div
                        v-if="itemView.images.length"
                        class="image-grid"
                    >
                        <figure
                            v-for="image in itemView.images"
                            :key="image.id"
                        >
                            <img
                                :src="image.url"
                                :alt="
                                    image.altText ||
                                    image.title ||
                                    itemView.prefLabel
                                "
                                loading="lazy"
                            />
                            <figcaption v-if="image.title || image.attribution">
                                {{ image.title }}
                                <small v-if="image.attribution">
                                    {{ image.attribution }}
                                </small>
                            </figcaption>
                        </figure>
                    </div>
                    <p
                        v-else
                        class="muted"
                    >
                        {{ $gettext("No images for this item.") }}
                    </p>
                </div>

                <div class="detail-block">
                    <div class="section-heading">
                        {{ $gettext("Authoritative source") }}
                    </div>
                    <p
                        v-if="itemView.isLocalUri || !itemView.uri"
                        class="muted"
                    >
                        {{
                            $gettext(
                                "Local list item only. No external identifier is recorded.",
                            )
                        }}
                    </p>
                    <a
                        v-else
                        class="source-link"
                        :href="itemView.uri"
                        target="_blank"
                        rel="noopener noreferrer"
                    >
                        <strong>{{ itemView.uriHost }}</strong>
                        <span class="source-uri">{{ itemView.uri }}</span>
                        <i
                            class="pi pi-external-link"
                            aria-hidden="true"
                        />
                    </a>
                </div>

                <div
                    v-if="narrowerOptions.length"
                    class="detail-block"
                >
                    <div class="section-heading">
                        {{ $gettext("Narrower items") }}
                    </div>
                    <div class="narrower-list">
                        <Button
                            v-for="option in narrowerOptions"
                            :key="option.id"
                            :label="option.label"
                            severity="secondary"
                            variant="outlined"
                            size="small"
                            @click="focusedId = option.id"
                        />
                    </div>
                </div>
            </template>
        </section>

        <footer class="drawer-footer">
            <Button
                :label="
                    isMultiValue
                        ? $gettext('Clear all')
                        : $gettext('Clear field')
                "
                severity="secondary"
                variant="outlined"
                :disabled="!selectedValues.length"
                @click="clearValues"
            />
            <template v-if="isMultiValue">
                <Button
                    v-if="isFocusedSelected"
                    icon="pi pi-minus"
                    severity="danger"
                    variant="outlined"
                    :label="
                        $gettext('Remove “%{label}”', {
                            label: focusedOption?.label ?? '',
                        })
                    "
                    @click="toggleFocused"
                />
                <Button
                    v-else
                    icon="pi pi-plus"
                    :disabled="!focusedOption"
                    :label="
                        $gettext('Add “%{label}”', {
                            label: focusedOption?.label ?? '',
                        })
                    "
                    @click="toggleFocused"
                />
            </template>
            <Button
                v-else-if="isFocusedSelected"
                icon="pi pi-check"
                :label="$gettext('Currently selected')"
                :disabled="true"
            />
            <Button
                v-else
                :disabled="!focusedOption"
                :label="
                    $gettext('Use “%{label}”', {
                        label: focusedOption?.label ?? '',
                    })
                "
                @click="useFocused"
            />
        </footer>
    </Drawer>
</template>

<style scoped>
.drawer-header {
    display: flex;
    flex: 1;
    flex-direction: column;
    gap: 0.5rem;
    min-inline-size: 0;
}

.drawer-title {
    margin: 0;
    font-size: 1.75rem;
    font-weight: 600;
}

.list-summary {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.25rem 1rem;
    color: var(--p-text-muted-color);
    font-size: 1.2rem;
}

.multi-value-badge {
    padding: 0.1rem 0.6rem;
    border-radius: 1rem;
    background: var(--p-highlight-background);
    color: var(--p-highlight-color);
    font-weight: 600;
}

.item-picker {
    margin-block-start: 0.25rem;
    border-radius: 0.2rem;
}

/* Same 1.2rem size and 0.2rem corners as the dropdowns in Advanced Search.
   The modular report theme sets Select labels, option lists and inputs to
   1.4rem with !important, so these need !important and a more specific
   selector to win. The option list is teleported to <body>. */
.item-picker :deep(.p-select-label) {
    font-size: 1.2rem !important;
}

:global(.p-select-overlay.browse-drawer-picker-overlay) {
    border-radius: 0.2rem;
    font-size: 1.2rem !important;
}

:global(.browse-drawer-picker-overlay .p-select-list),
:global(.browse-drawer-picker-overlay .p-inputtext) {
    font-size: 1.2rem !important;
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

/* Searching: name on the first line; parents and the matched label below.
   In long lists the second line is kept even when empty, so every row is
   the same height. */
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

.picker-option-path {
    flex-shrink: 1;
}

.picker-option-match {
    flex-shrink: 0;
    max-inline-size: 100%;
}

.picker-option-language {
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

.filter-clear {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 0.2rem;
    border: 0;
    border-radius: 0.2rem;
    background: none;
    color: var(--p-text-muted-color);
    cursor: pointer;
}

.filter-clear:hover {
    color: var(--p-text-color);
}

.filter-clear:focus-visible {
    outline: 0.1rem solid var(--p-primary-color);
}

.selected-check {
    margin-inline-start: 0.5rem;
    color: var(--p-primary-color);
}

.recently-viewed {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 0.25rem 0.5rem;
    font-size: 1.2rem;
}

.recently-viewed-label {
    color: var(--p-text-muted-color);
}

.recently-viewed-separator {
    color: var(--p-text-muted-color);
}

.recently-viewed-current {
    font-weight: 600;
}

/* Buttons styled as links: they switch the item shown, not the page. */
.recently-viewed-link {
    padding: 0;
    border: none;
    background: none;
    color: var(--p-primary-color);
    font: inherit;
    text-decoration: underline;
    text-underline-offset: 0.2rem;
    cursor: pointer;
}

.recently-viewed-link:hover,
.recently-viewed-link:focus-visible {
    text-decoration-thickness: 0.2rem;
}

.selected-only-toggle {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    font-size: 1.2rem;
    font-weight: 400;
    cursor: pointer;
}

.current-values,
.item-details,
.drawer-footer {
    padding-inline: 1.5rem;
}

/* Header and Currently Selected use the same theme colors as the modular
   report's drawers (.report-drawer-header and .report-drawer-panel).
   Vue compiles ":global(.a) .b" to just ".a", so dark-mode rules keep the
   whole selector inside :global(). The header is inside openvue's Drawer,
   so its rules are global too. */
:global(.browse-drawer-header) {
    background: color-mix(in srgb, var(--p-surface-100), var(--p-surface-200));
}

:global(.arches-dark .browse-drawer-header) {
    background: color-mix(in srgb, var(--p-surface-800), var(--p-surface-900));
}

.current-values {
    padding-block: 1rem;
    border-block-end: 0.1rem solid var(--p-content-border-color);
    background: var(--p-surface-50);
}

:global(.arches-dark .current-values) {
    background: var(--p-surface-900);
}

.current-value-list {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
}

/* Chips use the page background so they stand out from the tinted section. */
.current-value-list .p-chip {
    padding-inline: 1.2rem;
    border: 0.1rem solid
        color-mix(
            in srgb,
            var(--p-primary-color) 35%,
            var(--p-content-border-color)
        );
    background: var(--p-content-background);
    color: var(--p-text-color);
    font-size: 1.2rem;
}

.current-value-list .p-chip.focused {
    border-color: var(--p-primary-color);
    box-shadow: 0 0 0 0.1rem var(--p-primary-color);
}

.current-value-list .p-chip.not-in-list {
    border-color: var(--p-orange-400);
}

.chip-label {
    padding: 0;
    border: none;
    background: none;
    color: inherit;
    font: inherit;
    cursor: pointer;
}

.chip-remove {
    display: inline-flex;
    padding: 0;
    border: none;
    background: none;
    color: var(--p-text-muted-color);
    cursor: pointer;
}

/* Hidden but still taking its space, so chips don't shift when another
   chip is shown. Hidden elements are also left out of the Tab order. */
.chip-remove.inactive {
    visibility: hidden;
}

.chip-remove:hover,
.chip-remove:focus-visible {
    color: var(--p-red-600);
}

.not-in-list .chip-label {
    color: var(--p-orange-700);
    cursor: help;
}

/* Lighter shades keep these readable on the dark background. */
:global(.arches-dark .current-values .chip-remove:hover),
:global(.arches-dark .current-values .chip-remove:focus-visible) {
    color: var(--p-red-400);
}

:global(.arches-dark .current-values .not-in-list .chip-label) {
    color: var(--p-orange-300);
}

.item-details {
    flex: 1;
    overflow-y: auto;
    padding-block: 1.5rem;
}

.breadcrumbs {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.25rem;
    color: var(--p-text-muted-color);
    font-size: 1.2rem;
}

.item-title {
    margin-block: 0.25rem 0.4rem;
    font-size: 1.6rem;
    font-weight: 600;
}

.label-list {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: 0.5rem 1rem;
    margin-block: 0 1.25rem;
}

.label-list dt {
    color: var(--p-text-muted-color);
    font-weight: 600;
}

.label-list dd {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin: 0;
}

.label-tag {
    padding: 0.1rem 0.6rem;
    border: 0.1rem solid var(--p-content-border-color);
    border-radius: 1rem;
    background: var(--p-surface-50);
    font-size: 1.3rem;
}

/* surface-50 stays near-white in dark mode, where text is white. */
:global(.arches-dark .item-details .label-tag) {
    background: var(--p-surface-800);
}

.section-heading {
    margin-block-end: 0.25rem;
    color: var(--p-text-muted-color);
    font-size: 1.3rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
}

.note p {
    margin-block: 0 1rem;
    line-height: 1.5;
}

.muted {
    margin-block: 0 1rem;
    color: var(--p-text-muted-color);
    font-style: italic;
}

.detail-block {
    margin-block-end: 2rem;
}

.notes {
    margin-block-start: 1rem;
}

/* Sections are spaced by .detail-block alone, so their last element adds none. */
.detail-block > :last-child,
.note:last-child p {
    margin-block-end: 0;
}

/* auto-fit lets one or two images fill the row instead of keeping empty
   columns; images keep their own shape (no crop) up to a height cap. */
.image-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr));
    gap: 0.75rem;
    align-items: start;
}

.image-grid figure {
    margin: 0;
}

.image-grid img {
    display: block;
    max-inline-size: 100%;
    max-block-size: 40rem;
    object-fit: contain;
    border: 0.1rem solid var(--p-content-border-color);
    border-radius: 0.4rem;
}

.image-grid figcaption {
    font-size: 1.1rem;
}

.source-link {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.25rem 0.75rem;
    padding: 0.75rem 1rem;
    border: 0.1rem solid var(--p-content-border-color);
    border-radius: 0.4rem;
    color: inherit;
    text-decoration: none;
}

.source-link:hover {
    border-color: var(--p-primary-color);
}

.source-uri {
    flex: 1;
    min-inline-size: 0;
    overflow-wrap: anywhere;
    color: var(--p-text-muted-color);
    font-size: 1.1rem;
}

.narrower-list {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
}

.drawer-footer {
    display: flex;
    justify-content: flex-end;
    gap: 0.75rem;
    padding-block: 1rem;
    border-block-start: 0.1rem solid var(--p-content-border-color);
    background: var(--p-content-hover-background);
}

/* The small buttons ("+N more" and the Narrower items) use 1.2rem too. The
   report theme sizes small buttons with a token, not !important. */
.p-button.p-button-sm {
    font-size: 1.2rem;
}

/* Same 1.2rem size and 0.2rem corners as the Advanced Search buttons. The
   modular report theme sets 1.4rem with !important on
   ".p-button:not(.p-button-sm):not(.p-button-lg)", so this repeats that
   selector under .drawer-footer to be more specific. */
.drawer-footer .p-button:not(.p-button-sm):not(.p-button-lg) {
    border-radius: 0.2rem;
    font-size: 1.2rem !important;
}
</style>
