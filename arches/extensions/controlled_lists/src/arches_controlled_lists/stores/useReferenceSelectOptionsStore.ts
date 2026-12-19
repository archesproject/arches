import { defineStore } from "pinia";

import {
    fetchControlledListOptions,
    fetchReferenceSelectItemDetails,
} from "@/arches_controlled_lists/datatypes/reference-select/api.ts";
import { useLanguageScopedCache } from "@/arches_vue_components/stores/useLanguageScopedCache.ts";

import type {
    ReferenceSelectItemDetails,
    ReferenceSelectTreeNode,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

export const useReferenceSelectOptionsStore = defineStore(
    "arches_controlled_lists:referenceSelectOptions",
    () => {
        const currentLanguageCache = useLanguageScopedCache(
            () => new Map<string, Promise<ReferenceSelectTreeNode[]>>(),
        );
        const itemDetailFetches = new Map<
            string,
            Promise<ReferenceSelectItemDetails>
        >();

        function fetchWidgetOptions(
            graphSlug: string,
            nodeAlias: string,
            includeNotes = false,
        ): Promise<ReferenceSelectTreeNode[]> {
            const key = `${graphSlug}:${nodeAlias}:${includeNotes}`;
            const { languageCode, cache } = currentLanguageCache();
            if (!cache.has(key)) {
                cache.set(
                    key,
                    fetchControlledListOptions(
                        graphSlug,
                        nodeAlias,
                        languageCode,
                        includeNotes,
                    ),
                );
            }
            return cache.get(key)!;
        }

        function fetchItemDetails(
            itemId: string,
        ): Promise<ReferenceSelectItemDetails> {
            if (!itemDetailFetches.has(itemId)) {
                const request = fetchReferenceSelectItemDetails(itemId).catch(
                    (error) => {
                        itemDetailFetches.delete(itemId);
                        throw error;
                    },
                );
                itemDetailFetches.set(itemId, request);
            }
            return itemDetailFetches.get(itemId)!;
        }

        return { fetchWidgetOptions, fetchItemDetails };
    },
);
