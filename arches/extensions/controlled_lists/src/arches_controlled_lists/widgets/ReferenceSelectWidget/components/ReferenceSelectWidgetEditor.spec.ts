import { beforeEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import OpenVue from "openvue/config";
import TreeSelect from "openvue/treeselect";

import ReferenceSelectWidgetEditor from "@/arches_controlled_lists/widgets/ReferenceSelectWidget/components/ReferenceSelectWidgetEditor.vue";

import type { VueWrapper } from "@vue/test-utils";
import type {
    ReferenceSelectAliasedNodeData,
    ReferenceSelectDatatypeCardXNodeXWidgetData,
    ReferenceSelectNodeValue,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

vi.mock("vue3-gettext", () => ({
    useGettext: () => ({
        $gettext: (text: string) => text,
        current: "en",
    }),
}));

function labels(listItemId: string, text: string) {
    return [
        {
            id: `${listItemId}-label`,
            language_id: "en",
            list_item_id: listItemId,
            value: text,
            valuetype_id: "prefLabel",
        },
    ];
}

function option(listItemId: string, text: string) {
    return {
        list_item_id: listItemId,
        display_value: text,
        list_item_values: labels(listItemId, text),
        sortorder: 0,
        uri: `http://example.org/${listItemId}`,
        children: [],
    };
}

vi.mock(
    "@/arches_controlled_lists/stores/useReferenceSelectOptionsStore.ts",
    () => ({
        useReferenceSelectOptionsStore: () => ({
            fetchWidgetOptions: () =>
                Promise.resolve([
                    option("gold", "gold"),
                    option("red", "red"),
                    option("silver", "silver"),
                ]),
        }),
    }),
);

function nodeValue(listItemId: string, text: string): ReferenceSelectNodeValue {
    return {
        list_id: `${listItemId}-label`,
        labels: labels(listItemId, text),
        uri: `http://example.org/${listItemId}`,
    };
}

function makeWidget(): ReferenceSelectDatatypeCardXNodeXWidgetData {
    return {
        card: {
            name: "Color",
            sortorder: 0,
            cardid: "card",
            nodegroup_id: "nodegroup",
            nodes: [],
            visible: true,
        },
        config: {},
        id: "widget",
        label: "Color",
        node: {
            alias: "color_type",
            isrequired: false,
            nodeid: "node",
            datatype: "reference",
            config: { controlledList: "colors", multiValue: true },
        },
        sortorder: 0,
        visible: true,
        widget: {
            widgetid: "reference-select-widget",
            component: "ReferenceSelectWidget",
        },
    } as ReferenceSelectDatatypeCardXNodeXWidgetData;
}

function mountEditor(values: ReferenceSelectNodeValue[]): VueWrapper {
    return mount(ReferenceSelectWidgetEditor, {
        props: {
            cardXNodeXWidgetData: makeWidget(),
            aliasedNodeData: {
                node_value: values,
                display_value: "",
                details: [],
            },
            graphSlug: "graph",
            nodeAlias: "color_type",
            systemLanguageCode: "en",
        },
        global: { plugins: [[OpenVue, { theme: "none" }]] },
    });
}

function emittedListItemIds(wrapper: VueWrapper): (string | undefined)[] {
    const events = wrapper.emitted("update:aliasedNodeData") as [
        ReferenceSelectAliasedNodeData,
    ][];
    return (events.at(-1)![0].node_value ?? []).map(
        (value) => value.labels[0]?.list_item_id,
    );
}

describe("ReferenceSelectWidgetEditor", () => {
    beforeEach(() => {
        vi.stubGlobal(
            "matchMedia",
            vi.fn().mockReturnValue({
                matches: false,
                addEventListener: vi.fn(),
                removeEventListener: vi.fn(),
            }),
        );
    });

    it("keeps a stored value that is no longer in the list when the selection changes", async () => {
        const wrapper = mountEditor([
            nodeValue("retired-item", "Brassy Yellow"),
            nodeValue("red", "red"),
        ]);
        await flushPromises();

        wrapper.findComponent(TreeSelect).vm.$emit("update:modelValue", {
            "retired-item": true,
            red: true,
            gold: true,
        });

        expect(emittedListItemIds(wrapper)).toEqual([
            "retired-item",
            "red",
            "gold",
        ]);
    });
});
