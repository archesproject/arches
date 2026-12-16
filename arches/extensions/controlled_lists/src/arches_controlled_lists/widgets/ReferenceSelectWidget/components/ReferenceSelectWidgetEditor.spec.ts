import { beforeEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import OpenVue from "openvue/config";
import TreeSelect from "openvue/treeselect";

import ReferenceSelectWidgetEditor from "@/arches_controlled_lists/widgets/ReferenceSelectWidget/components/ReferenceSelectWidgetEditor.vue";
import ReferenceSelectBrowseDrawer from "@/arches_controlled_lists/widgets/ReferenceSelectWidget/components/ReferenceSelectWidgetEditor/components/ReferenceSelectBrowseDrawer.vue";

import type { VueWrapper } from "@vue/test-utils";
import type {
    ReferenceSelectAliasedNodeData,
    ReferenceSelectDatatypeCardXNodeXWidgetData,
    ReferenceSelectNodeValue,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

vi.mock("vue3-gettext", () => ({
    useGettext: () => ({
        $gettext: (text: string) => text,
        $ngettext: (singular: string) => singular,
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
            fetchItemDetails: () => new Promise(() => {}),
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

function makeWidget(
    config: { showBrowseList?: boolean } = {},
    multiValue = true,
): ReferenceSelectDatatypeCardXNodeXWidgetData {
    return {
        card: {
            name: "Color",
            sortorder: 0,
            cardid: "card",
            nodegroup_id: "nodegroup",
            nodes: [],
            visible: true,
        },
        config,
        id: "widget",
        label: "Color",
        node: {
            alias: "color_type",
            isrequired: false,
            nodeid: "node",
            datatype: "reference",
            config: { controlledList: "colors", multiValue },
        },
        sortorder: 0,
        visible: true,
        widget: {
            widgetid: "reference-select-widget",
            component: "ReferenceSelectWidget",
        },
    } as ReferenceSelectDatatypeCardXNodeXWidgetData;
}

function mountEditor(
    values: ReferenceSelectNodeValue[],
    widget = makeWidget(),
): VueWrapper {
    return mount(ReferenceSelectWidgetEditor, {
        props: {
            cardXNodeXWidgetData: widget,
            aliasedNodeData: {
                node_value: values,
                display_value: "",
                details: [],
            },
            graphSlug: "graph",
            nodeAlias: "color_type",
            systemLanguageCode: "en",
        },
        global: {
            plugins: [[OpenVue, { theme: "none" }]],
            mocks: { $gettext: (text: string) => text },
        },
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

    it("shows the Browse List button by default", async () => {
        const wrapper = mountEditor([]);
        await flushPromises();

        expect(wrapper.text()).toContain("Browse List");
        expect(
            wrapper.findComponent(ReferenceSelectBrowseDrawer).exists(),
        ).toBe(true);
    });

    it("hides the Browse List button when the field turns it off", async () => {
        const wrapper = mountEditor([], makeWidget({ showBrowseList: false }));
        await flushPromises();

        expect(wrapper.text()).not.toContain("Browse List");
        expect(
            wrapper.findComponent(ReferenceSelectBrowseDrawer).exists(),
        ).toBe(false);
    });

    it("passes the field's values to the drawer in field order", async () => {
        const wrapper = mountEditor([
            nodeValue("red", "red"),
            nodeValue("gold", "gold"),
        ]);
        await flushPromises();

        expect(
            wrapper
                .findComponent(ReferenceSelectBrowseDrawer)
                .props("selectedValues"),
        ).toEqual([
            { id: "red", label: "red" },
            { id: "gold", label: "gold" },
        ]);
    });

    it("adds a value after the existing ones", async () => {
        const wrapper = mountEditor([
            nodeValue("red", "red"),
            nodeValue("gold", "gold"),
        ]);
        await flushPromises();

        wrapper
            .findComponent(ReferenceSelectBrowseDrawer)
            .vm.$emit("add", "silver");

        expect(emittedListItemIds(wrapper)).toEqual(["red", "gold", "silver"]);
    });

    it("removes a value and keeps the others in order", async () => {
        const wrapper = mountEditor([
            nodeValue("red", "red"),
            nodeValue("gold", "gold"),
            nodeValue("silver", "silver"),
        ]);
        await flushPromises();

        wrapper
            .findComponent(ReferenceSelectBrowseDrawer)
            .vm.$emit("remove", "gold");

        expect(emittedListItemIds(wrapper)).toEqual(["red", "silver"]);
    });

    it("replaces the value of a single-value field", async () => {
        const wrapper = mountEditor(
            [nodeValue("red", "red")],
            makeWidget({}, false),
        );
        await flushPromises();

        wrapper
            .findComponent(ReferenceSelectBrowseDrawer)
            .vm.$emit("use", "gold");

        expect(emittedListItemIds(wrapper)).toEqual(["gold"]);
    });

    it("clears the field", async () => {
        const wrapper = mountEditor([nodeValue("red", "red")]);
        await flushPromises();

        wrapper.findComponent(ReferenceSelectBrowseDrawer).vm.$emit("clear");

        const events = wrapper.emitted("update:aliasedNodeData") as [
            ReferenceSelectAliasedNodeData,
        ][];
        expect(events.at(-1)![0].node_value).toBeNull();
    });

    it("keeps a stored value that is no longer in the list", async () => {
        const wrapper = mountEditor([
            nodeValue("retired-item", "Brassy Yellow"),
            nodeValue("red", "red"),
        ]);
        await flushPromises();

        wrapper
            .findComponent(ReferenceSelectBrowseDrawer)
            .vm.$emit("add", "gold");

        expect(emittedListItemIds(wrapper)).toEqual([
            "retired-item",
            "red",
            "gold",
        ]);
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
