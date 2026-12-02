import { defineStore } from "pinia";

import {
    fetchControlledListOptions,
    fetchReferenceSelectItemDetails,
} from "@/arches_controlled_lists/datatypes/reference-select/api.ts";

import type {
    ReferenceSelectItemDetails,
    ReferenceSelectTreeNode,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

export const useReferenceSelectOptionsStore = defineStore(
    "arches_controlled_lists:referenceSelectOptions",
    () => {
        const inflightFetches = new Map<
            string,
            Map<string, Promise<ReferenceSelectTreeNode[]>>
        >();
        const itemDetailFetches = new Map<
            string,
            Promise<ReferenceSelectItemDetails>
        >();

        function getNodeAliasCache(
            graphSlug: string,
        ): Map<string, Promise<ReferenceSelectTreeNode[]>> {
            if (!inflightFetches.has(graphSlug)) {
                inflightFetches.set(graphSlug, new Map());
            }
            return inflightFetches.get(graphSlug)!;
        }

        function fetchWidgetOptions(
            graphSlug: string,
            nodeAlias: string,
        ): Promise<ReferenceSelectTreeNode[]> {
            const nodeAliasCache = getNodeAliasCache(graphSlug);
            if (!nodeAliasCache.has(nodeAlias)) {
                nodeAliasCache.set(
                    nodeAlias,
                    fetchControlledListOptions(graphSlug, nodeAlias),
                );
            }
            return nodeAliasCache.get(nodeAlias)!;
        }

        // Cached per list item. A failed fetch is dropped from the cache so
        // that showing the item again retries it.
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
