<script setup lang="ts">
import { computed } from "vue";

import { useGettext } from "vue3-gettext";

import Button from "openvue/button";

import {
    METADATA_CHOICES,
    NOTE_CHOICES,
} from "@/arches_controlled_lists/constants.ts";
import { getItemLabel } from "@/arches_controlled_lists/utils.ts";
import {
    getImageMetadata,
    getItemAltLabels,
    getItemNotes,
    isLocalListItemUri,
} from "@/arches_controlled_lists/datatypes/reference-select/utils.ts";

import type {
    ReferenceSelectBrowseOption,
    ReferenceSelectItemDetails,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

const VIEW_ITEM_EVENT = "view-item" as const;

const { details, narrowerOptions, preferredLanguageCode, systemLanguageCode } =
    defineProps<{
        details: ReferenceSelectItemDetails;
        narrowerOptions: ReferenceSelectBrowseOption[];
        preferredLanguageCode: string;
        systemLanguageCode: string;
    }>();

const emit = defineEmits<{
    (event: typeof VIEW_ITEM_EVENT, listItemId: string): void;
}>();

const { $gettext } = useGettext();

const noteTypeLabels = computed<Record<string, string>>(() => ({
    [NOTE_CHOICES.scope]: $gettext("Scope note"),
    [NOTE_CHOICES.definition]: $gettext("Definition"),
    [NOTE_CHOICES.example]: $gettext("Example"),
    [NOTE_CHOICES.history]: $gettext("History note"),
    [NOTE_CHOICES.editorial]: $gettext("Editorial note"),
    [NOTE_CHOICES.change]: $gettext("Change note"),
    [NOTE_CHOICES.note]: $gettext("Note"),
    [NOTE_CHOICES.description]: $gettext("Description"),
}));

const prefLabel = computed(
    () =>
        getItemLabel(details.item, preferredLanguageCode, systemLanguageCode)
            .value,
);
const breadcrumbs = computed(() =>
    details.ancestors.map(
        (ancestor) =>
            getItemLabel(ancestor, preferredLanguageCode, systemLanguageCode)
                .value,
    ),
);
const altLabels = computed(() =>
    getItemAltLabels(details.item, preferredLanguageCode),
);
const notes = computed(() => getItemNotes(details.item, preferredLanguageCode));
const images = computed(() =>
    details.item.images.map((image) => ({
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
);
const hasExternalSource = computed(
    () => details.item.uri !== "" && !isLocalListItemUri(details.item.uri),
);
const sourceHost = computed(() => hostOf(details.item.uri));

function hostOf(uri: string): string {
    try {
        return new URL(uri).host;
    } catch {
        return uri;
    }
}
</script>

<template>
    <div class="list-item-details">
        <div class="section-heading">{{ $gettext("Reviewing Item") }}</div>
        <nav
            v-if="breadcrumbs.length > 0"
            class="breadcrumbs"
            :aria-label="$gettext('Broader items')"
        >
            <template
                v-for="(crumb, index) in breadcrumbs"
                :key="index"
            >
                <span>{{ crumb }}</span>
                <i
                    class="pi pi-angle-right"
                    aria-hidden="true"
                />
            </template>
        </nav>
        <h5 class="item-title">{{ prefLabel }}</h5>

        <dl
            v-if="altLabels.length > 0"
            class="label-list"
        >
            <dt>{{ $gettext("Alternate labels") }}</dt>
            <dd>
                <span
                    v-for="altLabel in altLabels"
                    :key="altLabel.id"
                    class="label-tag"
                >
                    {{ altLabel.value }}
                </span>
            </dd>
        </dl>

        <div class="detail-block notes">
            <div
                v-for="note in notes"
                :key="note.id"
                class="note"
            >
                <div class="section-heading">
                    {{ noteTypeLabels[note.valuetype_id] ?? note.valuetype_id }}
                </div>
                <p>{{ note.value }}</p>
            </div>
            <p
                v-if="notes.length === 0"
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
                v-if="images.length > 0"
                class="image-grid"
            >
                <figure
                    v-for="image in images"
                    :key="image.id"
                >
                    <img
                        loading="lazy"
                        :src="image.url"
                        :alt="image.altText || image.title || prefLabel"
                    />
                    <figcaption v-if="image.title || image.attribution">
                        <span>{{ image.title }}</span>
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
            <a
                v-if="hasExternalSource"
                class="source-link"
                target="_blank"
                rel="noopener noreferrer"
                :href="details.item.uri"
            >
                <strong>{{ sourceHost }}</strong>
                <span class="source-uri">{{ details.item.uri }}</span>
                <i
                    class="pi pi-external-link"
                    aria-hidden="true"
                />
            </a>
            <p
                v-else
                class="muted"
            >
                {{
                    $gettext(
                        "Local list item only. No external identifier is recorded.",
                    )
                }}
            </p>
        </div>

        <div
            v-if="narrowerOptions.length > 0"
            class="detail-block"
        >
            <div class="section-heading">
                {{ $gettext("Narrower items") }}
            </div>
            <div class="narrower-list">
                <Button
                    v-for="option in narrowerOptions"
                    :key="option.id"
                    severity="secondary"
                    variant="outlined"
                    size="small"
                    :label="option.label"
                    @click="emit(VIEW_ITEM_EVENT, option.id)"
                />
            </div>
        </div>
    </div>
</template>

<style scoped>
.section-heading {
    margin-block-end: 0.25rem;
    color: var(--p-text-muted-color);
    font-size: 1.3rem;
    font-weight: 700;
    letter-spacing: 0.05rem;
    text-transform: uppercase;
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
    padding-block: 0.1rem;
    padding-inline: 0.6rem;
    border: 0.1rem solid var(--p-content-border-color);
    border-radius: 1rem;
    background: var(--p-surface-50);
    font-size: 1.3rem;
}

:global(.arches-dark .list-item-details .label-tag) {
    background: var(--p-surface-800);
}

.detail-block {
    margin-block-end: 2rem;
}

.notes {
    margin-block-start: 1rem;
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

.detail-block > :last-child,
.note:last-child p {
    margin-block-end: 0;
}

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
    display: flex;
    flex-direction: column;
    font-size: 1.1rem;
}

.source-link {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.25rem 0.75rem;
    padding-block: 0.75rem;
    padding-inline: 1rem;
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
</style>
