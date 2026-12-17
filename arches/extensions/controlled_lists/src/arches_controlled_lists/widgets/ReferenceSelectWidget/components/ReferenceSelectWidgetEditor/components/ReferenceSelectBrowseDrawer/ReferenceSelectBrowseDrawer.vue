<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";

import { useGettext } from "vue3-gettext";

import Button from "openvue/button";
import Drawer from "openvue/drawer";
import Message from "openvue/message";

import ListItemDetails from "@/arches_controlled_lists/widgets/ReferenceSelectWidget/components/ReferenceSelectWidgetEditor/components/ReferenceSelectBrowseDrawer/components/ListItemDetails.vue";
import ListItemPicker from "@/arches_controlled_lists/widgets/ReferenceSelectWidget/components/ReferenceSelectWidgetEditor/components/ReferenceSelectBrowseDrawer/components/ListItemPicker.vue";
import SelectedValueChips from "@/arches_controlled_lists/widgets/ReferenceSelectWidget/components/ReferenceSelectWidgetEditor/components/ReferenceSelectBrowseDrawer/components/SelectedValueChips.vue";

import { useReferenceSelectOptionsStore } from "@/arches_controlled_lists/stores/useReferenceSelectOptionsStore.ts";
import { flattenBrowseOptions } from "@/arches_controlled_lists/datatypes/reference-select/utils.ts";

import type {
    ReferenceSelectItemDetails,
    ReferenceSelectSelectedValue,
    ReferenceSelectTreeNode,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

const UPDATE_VISIBLE_EVENT = "update:visible" as const;
const USE_EVENT = "use" as const;
const ADD_EVENT = "add" as const;
const REMOVE_EVENT = "remove" as const;
const CLEAR_EVENT = "clear" as const;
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
    selectedValues: ReferenceSelectSelectedValue[];
    isMultiValue: boolean;
    preferredLanguageCode: string;
    systemLanguageCode: string;
}>();

const emit = defineEmits<{
    (event: typeof UPDATE_VISIBLE_EVENT, value: boolean): void;
    (event: typeof USE_EVENT, listItemId: string): void;
    (event: typeof ADD_EVENT, listItemId: string): void;
    (event: typeof REMOVE_EVENT, listItemId: string): void;
    (event: typeof CLEAR_EVENT): void;
}>();

const { $gettext, $ngettext } = useGettext();
const referenceSelectOptionsStore = useReferenceSelectOptionsStore();

const viewedItemId = ref<string | null>(null);
const recentIds = ref<string[]>([]);
const listName = ref("");
const loadedDetails = reactive(new Map<string, ReferenceSelectItemDetails>());
const failedItemIds = reactive(new Set<string>());

const browseOptions = computed(() => flattenBrowseOptions(options));
const optionsById = computed(
    () => new Map(browseOptions.value.map((option) => [option.id, option])),
);
const listItemIds = computed(() => new Set(optionsById.value.keys()));
const selectedIds = computed(() =>
    selectedValues
        .map((selectedValue) => selectedValue.id)
        .filter((listItemId) => optionsById.value.has(listItemId)),
);
const viewedOption = computed(() => {
    if (viewedItemId.value === null) {
        return undefined;
    }
    return optionsById.value.get(viewedItemId.value);
});
const isViewedSelected = computed(
    () =>
        viewedItemId.value !== null &&
        selectedIds.value.includes(viewedItemId.value),
);
const narrowerOptions = computed(() =>
    browseOptions.value.filter(
        (option) => option.parentId === viewedItemId.value,
    ),
);
const recentOptions = computed(() =>
    recentIds.value
        .map((listItemId) => optionsById.value.get(listItemId))
        .filter((option) => option !== undefined),
);
const shownItemId = computed(() => (visible ? viewedItemId.value : null));
const details = computed(() => {
    if (shownItemId.value === null) {
        return undefined;
    }
    return loadedDetails.get(shownItemId.value);
});
const hasDetailsError = computed(
    () => shownItemId.value !== null && failedItemIds.has(shownItemId.value),
);
const isLoadingDetails = computed(
    () =>
        shownItemId.value !== null &&
        details.value === undefined &&
        !hasDetailsError.value,
);
const viewedLabel = computed(() => viewedOption.value?.label ?? "");
const clearLabel = computed(() =>
    isMultiValue ? $gettext("Clear all") : $gettext("Clear field"),
);

watch(shownItemId, loadDetails, { immediate: true });
watch(viewedItemId, recordView);
watch(
    () => visible,
    (isVisible) => {
        if (!isVisible) {
            return;
        }
        recentIds.value = [];
        viewedItemId.value =
            selectedIds.value[0] ?? browseOptions.value[0]?.id ?? null;
        recordView(viewedItemId.value);
    },
    { immediate: true },
);

async function loadDetails(listItemId: string | null): Promise<void> {
    if (listItemId === null || loadedDetails.has(listItemId)) {
        return;
    }
    failedItemIds.delete(listItemId);
    try {
        const fetchedDetails =
            await referenceSelectOptionsStore.fetchItemDetails(listItemId);
        loadedDetails.set(listItemId, fetchedDetails);
        listName.value = fetchedDetails.listName;
    } catch {
        failedItemIds.add(listItemId);
    }
}

function recordView(listItemId: string | null): void {
    if (
        listItemId === null ||
        !optionsById.value.has(listItemId) ||
        recentIds.value.includes(listItemId)
    ) {
        return;
    }
    const nextRecentIds = [...recentIds.value, listItemId];
    while (nextRecentIds.length > RECENT_LIMIT) {
        nextRecentIds.splice(
            nextRecentIds.findIndex((recentId) => recentId !== listItemId),
            1,
        );
    }
    recentIds.value = nextRecentIds;
}

function replaceWithViewedItem(): void {
    if (viewedItemId.value !== null) {
        emit(USE_EVENT, viewedItemId.value);
    }
}

function addViewedItem(): void {
    if (viewedItemId.value !== null) {
        emit(ADD_EVENT, viewedItemId.value);
    }
}

function removeViewedItem(): void {
    if (viewedItemId.value !== null) {
        emit(REMOVE_EVENT, viewedItemId.value);
    }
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
            header: { class: 'browse-drawer-header' },
            content: { class: 'browse-drawer-content' },
        }"
        @update:visible="emit(UPDATE_VISIBLE_EVENT, $event)"
    >
        <template #header>
            <div class="drawer-header">
                <h4 class="drawer-title">{{ fieldLabel }}</h4>
                <div class="list-summary">
                    <span v-if="listName !== ''">{{ listName }}</span>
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
                <ListItemPicker
                    v-model:viewed-item-id="viewedItemId"
                    :options="browseOptions"
                    :selected-ids="selectedIds"
                    :is-multi-value="isMultiValue"
                    :preferred-language-code="preferredLanguageCode"
                    @close="emit(UPDATE_VISIBLE_EVENT, false)"
                />
                <nav
                    v-if="recentOptions.length > 1"
                    class="recently-viewed"
                    :aria-label="$gettext('Recently viewed items')"
                >
                    <span class="recently-viewed-label">
                        {{ $gettext("Recently viewed:") }}
                    </span>
                    <template
                        v-for="option in recentOptions"
                        :key="option.id"
                    >
                        <span
                            v-if="option.id === viewedItemId"
                            class="recently-viewed-current"
                            aria-current="true"
                        >
                            {{ option.label }}
                        </span>
                        <Button
                            v-else
                            class="recently-viewed-link"
                            variant="link"
                            :label="option.label"
                            @click="viewedItemId = option.id"
                        />
                    </template>
                </nav>
            </div>
        </template>

        <SelectedValueChips
            :selected-values="selectedValues"
            :list-item-ids="listItemIds"
            :viewed-item-id="viewedItemId"
            :is-multi-value="isMultiValue"
            @view-item="viewedItemId = $event"
            @remove="emit(REMOVE_EVENT, $event)"
        />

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
                v-else-if="hasDetailsError"
                severity="error"
            >
                <span>
                    {{ $gettext("This item's details could not be loaded.") }}
                </span>
            </Message>
            <ListItemDetails
                v-else-if="details"
                :details="details"
                :narrower-options="narrowerOptions"
                :preferred-language-code="preferredLanguageCode"
                :system-language-code="systemLanguageCode"
                @view-item="viewedItemId = $event"
            />
        </section>

        <footer class="drawer-footer">
            <Button
                severity="secondary"
                variant="outlined"
                :label="clearLabel"
                :disabled="selectedValues.length === 0"
                @click="emit(CLEAR_EVENT)"
            />
            <template v-if="isMultiValue">
                <Button
                    v-if="isViewedSelected"
                    icon="pi pi-minus"
                    severity="danger"
                    variant="outlined"
                    :label="
                        $gettext(
                            'Remove “%{label}”',
                            { label: viewedLabel },
                            true,
                        )
                    "
                    @click="removeViewedItem"
                />
                <Button
                    v-else
                    icon="pi pi-plus"
                    :disabled="viewedOption === undefined"
                    :label="
                        $gettext('Add “%{label}”', { label: viewedLabel }, true)
                    "
                    @click="addViewedItem"
                />
            </template>
            <Button
                v-else-if="isViewedSelected"
                icon="pi pi-check"
                :label="$gettext('Currently selected')"
                :disabled="true"
            />
            <Button
                v-else
                :disabled="viewedOption === undefined"
                :label="
                    $gettext('Use “%{label}”', { label: viewedLabel }, true)
                "
                @click="replaceWithViewedItem"
            />
        </footer>
    </Drawer>
</template>

<style scoped>
:global(.browse-drawer-header) {
    align-items: flex-start;
    border-block-end: 0.1rem solid var(--p-content-border-color);
    background: color-mix(in srgb, var(--p-surface-100), var(--p-surface-200));
}

:global(.arches-dark .browse-drawer-header) {
    background: color-mix(in srgb, var(--p-surface-800), var(--p-surface-900));
}

:global(.browse-drawer-content) {
    display: flex;
    flex-direction: column;
    padding: 0;
}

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
    padding-block: 0.1rem;
    padding-inline: 0.6rem;
    border-radius: 1rem;
    background: var(--p-highlight-background);
    color: var(--p-highlight-color);
    font-weight: 600;
}

.recently-viewed {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 0.25rem 0.75rem;
    font-size: 1.2rem;
}

.recently-viewed-label {
    color: var(--p-text-muted-color);
}

.recently-viewed-current {
    font-weight: 600;
}

.recently-viewed-link {
    padding: 0;
    font-size: 1.2rem;
}

.item-details {
    flex: 1;
    overflow-y: auto;
    padding-block: 1.5rem;
    padding-inline: 1.5rem;
}

.muted {
    margin: 0;
    color: var(--p-text-muted-color);
    font-style: italic;
}

.drawer-footer {
    display: flex;
    justify-content: flex-end;
    gap: 0.75rem;
    padding-block: 1rem;
    padding-inline: 1.5rem;
    border-block-start: 0.1rem solid var(--p-content-border-color);
    background: var(--p-content-hover-background);
}
</style>
