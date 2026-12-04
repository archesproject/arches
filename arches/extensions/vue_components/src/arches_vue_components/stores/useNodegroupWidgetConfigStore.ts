import { defineStore } from "pinia";

import { generateArchesURL } from "@/arches_vue_components/application/generate-arches-url.ts";
import { useWidgetConfigStore } from "@/arches_vue_components/stores/useWidgetConfigStore.ts";
import { useLanguageScopedCache } from "@/arches_vue_components/stores/useLanguageScopedCache.ts";

import type {
    CardXNodeXWidgetData,
    NodegroupWidgetConfig,
} from "@/arches_vue_components/types.ts";

async function requestNodegroupWidgetConfigs(
    graphSlug: string,
    nodegroupAlias: string,
): Promise<CardXNodeXWidgetData[]> {
    const response = await fetch(
        generateArchesURL(
            "arches_vue_components:api-card-x-node-x-widget-list-from-nodegroup",
            {
                graph_slug: graphSlug,
                nodegroup_alias: nodegroupAlias,
            },
        ),
    );

    const parsed = await response.json();

    if (!response.ok) {
        throw new Error(parsed.message ?? response.statusText);
    }

    return parsed;
}

async function requestGraphWidgetConfigs(
    graphSlug: string,
): Promise<Record<string, NodegroupWidgetConfig>> {
    const response = await fetch(
        generateArchesURL(
            "arches_vue_components:api-card-x-node-x-widget-list-from-graph",
            { graph_slug: graphSlug },
        ),
    );

    const parsed = await response.json();

    if (!response.ok) {
        throw new Error(parsed.message ?? response.statusText);
    }

    return parsed;
}

export const useNodegroupWidgetConfigStore = defineStore(
    "arches_vue_components:nodegroupWidgetConfig",
    () => {
        const widgetConfigStore = useWidgetConfigStore();

        const currentLanguageCaches = useLanguageScopedCache(() => ({
            nodegroupCaches: new Map<
                string,
                Map<string, Promise<CardXNodeXWidgetData[]>>
            >(),
            graphCache: new Map<
                string,
                Promise<Record<string, NodegroupWidgetConfig>>
            >(),
        }));

        function nodegroupCache(
            graphSlug: string,
        ): Map<string, Promise<CardXNodeXWidgetData[]>> {
            const cache = currentLanguageCaches().nodegroupCaches;
            if (!cache.has(graphSlug)) {
                cache.set(graphSlug, new Map());
            }

            return cache.get(graphSlug)!;
        }

        function fetchNodegroupWidgetConfigs(
            graphSlug: string,
            nodegroupAlias: string,
        ): Promise<CardXNodeXWidgetData[]> {
            const inner = nodegroupCache(graphSlug);

            if (!inner.has(nodegroupAlias)) {
                const promise = requestNodegroupWidgetConfigs(
                    graphSlug,
                    nodegroupAlias,
                );
                promise.catch(() => inner.delete(nodegroupAlias));
                inner.set(nodegroupAlias, promise);
            }

            return inner.get(nodegroupAlias)!;
        }

        function fetchGraphWidgetConfigs(
            graphSlug: string,
        ): Promise<Record<string, NodegroupWidgetConfig>> {
            const graphCache = currentLanguageCaches().graphCache;
            if (!graphCache.has(graphSlug)) {
                const inner = nodegroupCache(graphSlug);
                const promise = requestGraphWidgetConfigs(graphSlug).then(
                    (nodegroupWidgetConfigs) => {
                        for (const [
                            nodegroupAlias,
                            nodegroupWidgetConfig,
                        ] of Object.entries(nodegroupWidgetConfigs)) {
                            if (!inner.has(nodegroupAlias)) {
                                inner.set(
                                    nodegroupAlias,
                                    Promise.resolve(
                                        nodegroupWidgetConfig.card_x_node_x_widgets,
                                    ),
                                );
                            }
                            widgetConfigStore.cacheWidgetConfigs(
                                graphSlug,
                                nodegroupWidgetConfig.card_x_node_x_widgets,
                            );
                        }
                        return nodegroupWidgetConfigs;
                    },
                );
                promise.catch(() => graphCache.delete(graphSlug));
                graphCache.set(graphSlug, promise);
            }

            return graphCache.get(graphSlug)!;
        }

        return { fetchNodegroupWidgetConfigs, fetchGraphWidgetConfigs };
    },
);
