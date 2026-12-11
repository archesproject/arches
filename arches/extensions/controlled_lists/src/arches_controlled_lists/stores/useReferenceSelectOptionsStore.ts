import { defineStore } from "pinia";

import { fetchControlledListOptions } from "@/arches_controlled_lists/datatypes/reference-select/api.ts";
import { useLanguageScopedCache } from "@/arches_vue_components/stores/useLanguageScopedCache.ts";

import type { ReferenceSelectTreeNode } from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

export const useReferenceSelectOptionsStore = defineStore(
    "arches_controlled_lists:referenceSelectOptions",
    () => {
        const currentLanguageCache = useLanguageScopedCache(
            () =>
                new Map<
                    string,
                    Map<string, Promise<ReferenceSelectTreeNode[]>>
                >(),
        );

        function fetchWidgetOptions(
            graphSlug: string,
            nodeAlias: string,
        ): Promise<ReferenceSelectTreeNode[]> {
            const { languageCode, cache } = currentLanguageCache();
            if (!cache.has(graphSlug)) {
                cache.set(graphSlug, new Map());
            }
            const nodeAliasCache = cache.get(graphSlug)!;
            if (!nodeAliasCache.has(nodeAlias)) {
                nodeAliasCache.set(
                    nodeAlias,
                    fetchControlledListOptions(
                        graphSlug,
                        nodeAlias,
                        languageCode,
                    ),
                );
            }
            return nodeAliasCache.get(nodeAlias)!;
        }

        return { fetchWidgetOptions };
    },
);
