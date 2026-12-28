<script setup lang="ts">
import { computed, inject, onWatcherCleanup, ref, watch } from "vue";

import { useGettext } from "vue3-gettext";

import Button from "openvue/button";
import Skeleton from "openvue/skeleton";
import Tag from "openvue/tag";

import { generateArchesURL } from "@/arches_vue_components/application/generate-arches-url.ts";
import { fetchResourceDescriptor } from "@/arches_vue_components/components/MapComponent/api.ts";
import { mapContextKey } from "@/arches_vue_components/components/MapComponent/composables/useMapContext.ts";

import type { Feature } from "geojson";

import type {
    MapContext,
    ResourceDescriptor,
} from "@/arches_vue_components/components/MapComponent/types.ts";

const { features, context = undefined } = defineProps<{
    features: Feature[];
    context?: MapContext;
}>();

const index = defineModel<number>("index", { default: 0 });

const resolvedContext = context ?? inject(mapContextKey, null);

const { $gettext } = useGettext();

const isLoading = ref(false);
const descriptor = ref<ResourceDescriptor | null>(null);

const feature = computed(() => features[index.value]);
const resourceId = computed(
    () => feature.value?.properties?.resourceinstanceid ?? null,
);
const total = computed(() => features.length);
const isFirstLoad = computed(
    () => isLoading.value && descriptor.value === null,
);
const hasBadges = computed(() =>
    Boolean(descriptor.value?.graph_name || descriptor.value?.lifecycle_state),
);
const isShowingStaleContent = computed(
    () => isLoading.value && descriptor.value !== null,
);

watch(
    () => features,
    () => {
        index.value = 0;
    },
);

watch(
    resourceId,
    async (id) => {
        if (!id) {
            descriptor.value = null;
            resolvedContext?.clearFeatureHighlight();
            return;
        }

        const abortController = new AbortController();
        onWatcherCleanup(() => {
            abortController.abort();
        });

        isLoading.value = true;
        try {
            const fetchedDescriptor = await fetchResourceDescriptor(
                id,
                abortController.signal,
            );
            descriptor.value = fetchedDescriptor;
            resolvedContext?.showFeatureHighlight(
                fetchedDescriptor.geometries.flatMap((descriptorGeometry) =>
                    descriptorGeometry.geom.features.map(
                        (geometryFeature) => geometryFeature.geometry,
                    ),
                ),
            );
        } catch (error) {
            if (abortController.signal.aborted) {
                return;
            }
            descriptor.value = null;
            resolvedContext?.clearFeatureHighlight();
            console.error("Error fetching resource descriptor:", error);
        }
        isLoading.value = false;
    },
    { immediate: true },
);

function navigateToPreviousFeature(): void {
    index.value = (index.value - 1 + total.value) % total.value;
}

function navigateToNextFeature(): void {
    index.value = (index.value + 1) % total.value;
}
</script>

<template>
    <div class="popup">
        <div class="popup-pager">
            <Skeleton
                v-if="isFirstLoad"
                class="popup-title-skeleton"
                height="var(--popup-skeleton-height)"
                width="60%"
            />
            <div
                v-else
                class="popup-title"
            >
                {{ descriptor?.displayname ?? resourceId }}
            </div>
            <div class="popup-pager-actions">
                <Button
                    v-if="total > 1"
                    class="popup-pager-button"
                    icon="pi pi-chevron-left"
                    :rounded="true"
                    :aria-label="$gettext('Previous feature')"
                    @click="navigateToPreviousFeature"
                />
                <span class="popup-pager-count">
                    {{
                        $gettext("%{current} of %{total}", {
                            current: String(index + 1),
                            total: String(total),
                        })
                    }}
                </span>
                <Button
                    v-if="total > 1"
                    class="popup-pager-button"
                    icon="pi pi-chevron-right"
                    :rounded="true"
                    :aria-label="$gettext('Next feature')"
                    @click="navigateToNextFeature"
                />
                <Button
                    v-if="resolvedContext"
                    class="popup-pager-button"
                    icon="pi pi-times"
                    :rounded="true"
                    :aria-label="$gettext('Close')"
                    @click="resolvedContext.closeFeaturePopup"
                />
            </div>
        </div>

        <div
            class="popup-content"
            :class="{ 'popup-content-stale': isShowingStaleContent }"
            :aria-busy="isLoading"
        >
            <div
                v-if="hasBadges"
                class="popup-header"
            >
                <div class="popup-badges">
                    <Tag
                        v-if="descriptor?.graph_name"
                        class="popup-model-badge"
                        severity="secondary"
                        :icon="descriptor.graph_iconclass ?? undefined"
                        :value="descriptor.graph_name"
                        :rounded="true"
                    />
                    <Tag
                        v-if="descriptor?.lifecycle_state"
                        class="popup-status-badge"
                        severity="info"
                        :value="descriptor.lifecycle_state"
                        :rounded="true"
                    />
                </div>
            </div>

            <div
                v-if="isFirstLoad"
                class="popup-body"
            >
                <Skeleton height="var(--popup-skeleton-height)" />
                <Skeleton
                    height="var(--popup-skeleton-height)"
                    width="80%"
                />
            </div>
            <template v-else-if="descriptor">
                <!-- eslint-disable vue/no-v-html -->
                <div
                    v-if="descriptor.map_popup"
                    class="popup-body popup-html-content"
                    v-html="descriptor.map_popup"
                />
                <!-- eslint-enable vue/no-v-html -->
            </template>
        </div>

        <div
            v-if="resourceId"
            class="popup-footer"
        >
            <Button
                class="popup-footer-link"
                as="a"
                target="_blank"
                icon="pi pi-book"
                size="small"
                :href="
                    generateArchesURL('arches:resource_report', {
                        resourceid: resourceId,
                    })
                "
                :label="$gettext('Report')"
                :link="true"
            />
        </div>
    </div>
</template>

<style scoped>
.popup {
    /* Skeleton sets height inline, which the build's rem correction can't reach */
    --popup-skeleton-height: 1.6rem;
    display: flex;
    flex-direction: column;
    block-size: 100%;
    font-size: 1.35rem;
}

/* The title takes the free space, pushing the count and buttons to the end.
   A mid slate band rather than the primary color, so the header separates
   from the body without outweighing the record it introduces. */
.popup-pager {
    display: flex;
    align-items: center;
    gap: 0.95rem;
    min-block-size: 3rem;
    padding-block: 0.55rem;
    padding-inline: 0.95rem;
    background: var(--p-surface-200);
    color: var(--p-surface-800);
}

.popup-pager .popup-title,
.popup-pager .popup-title-skeleton {
    flex: 1;
    min-inline-size: 0;
}

.popup-pager .popup-title {
    overflow-wrap: anywhere;
    font-size: 1.5rem;
    font-weight: 500;
    line-height: 1.25;
}

.popup-pager-count {
    font-size: 1.15rem;
    font-weight: 600;
}

.popup-pager-actions {
    display: flex;
    flex-shrink: 0;
    align-items: center;
    gap: 0.35rem;
}

/* Plain icons on the slate band, shaded only on hover and press */
.popup-pager-button {
    --p-button-primary-background: transparent;
    --p-button-primary-border-color: transparent;
    --p-button-primary-color: var(--p-surface-800);
    --p-button-primary-hover-background: var(--p-surface-300);
    --p-button-primary-hover-border-color: var(--p-surface-300);
    --p-button-primary-hover-color: var(--p-surface-900);
    --p-button-primary-active-background: var(--p-surface-400);
    --p-button-primary-active-border-color: var(--p-surface-400);
    --p-button-primary-active-color: var(--p-surface-900);
    inline-size: 2.4rem;
    block-size: 2.4rem;
    padding: 0;
}

.popup-content {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-block-size: 0;
    overflow-y: auto;
    transition: opacity var(--p-transition-duration);
}

.popup-content-stale {
    opacity: 0.5;
}

.popup-header {
    display: flex;
    flex-direction: column;
    gap: 0.55rem;
    padding-block: 1.1rem 0.5rem;
    padding-inline: 1.45rem;
}

.popup-badges {
    --popup-badge-font-size: 1.1rem;
    display: flex;
    flex-wrap: wrap;
    gap: 0.25rem;
}

.popup-model-badge,
.popup-status-badge {
    --p-tag-icon-size: var(--popup-badge-font-size);
    font-size: var(--popup-badge-font-size);
    text-transform: uppercase;
}

.popup-body {
    display: flex;
    flex-direction: column;
    gap: 0.65rem;
    padding-block-end: 0.95rem;
    padding-inline: 1.45rem;
}

.popup-html-content {
    overflow-wrap: break-word;
}

.popup-html-content > :deep(*) {
    margin-block: 0;
}

.popup-footer {
    display: flex;
    align-items: center;
    padding-block: 0.6rem;
    padding-inline: 1.2rem;
    border-block-start: 0.1rem solid var(--p-content-border-color);
    background: var(--p-content-hover-background);
}

.popup-footer-link {
    padding-inline: 0.25rem;
    font-size: 1.25rem;
    font-weight: 600;
}
</style>
