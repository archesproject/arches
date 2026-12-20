import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import OpenVue from "openvue/config";
import Select from "openvue/select";

import ReferenceSelectBrowseDrawer from "@/arches_controlled_lists/widgets/ReferenceSelectWidget/components/ReferenceSelectWidgetEditor/components/ReferenceSelectBrowseDrawer/ReferenceSelectBrowseDrawer.vue";

import type { VueWrapper } from "@vue/test-utils";
import type { ControlledListItem } from "@/arches_controlled_lists/types.ts";
import type {
    ReferenceSelectSelectedValue,
    ReferenceSelectTreeNode,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

function interpolate(text: string, params: Record<string, string> = {}) {
    return text.replace(/%\{(\w+)\}/g, (_match, key) => params[key] ?? "");
}

vi.mock("vue3-gettext", () => ({
    useGettext: () => ({
        $gettext: interpolate,
        $ngettext: (
            singular: string,
            plural: string,
            count: number,
            params: Record<string, string>,
        ) => interpolate(count === 1 ? singular : plural, params),
        current: "en",
    }),
}));

vi.mock(
    "@/arches_controlled_lists/stores/useReferenceSelectOptionsStore.ts",
    () => ({
        useReferenceSelectOptionsStore: () => ({
            fetchItemDetails: (listItemId: string) =>
                Promise.resolve({
                    listId: "colors",
                    listName: "Color",
                    ancestors: [],
                    item: listItem(listItemId),
                }),
        }),
    }),
);

function listItem(listItemId: string): ControlledListItem {
    return {
        id: listItemId,
        list_id: "colors",
        uri: `http://vocab.getty.edu/aat/${listItemId}`,
        sortorder: 0,
        guide: false,
        values: [
            {
                id: `${listItemId}-label`,
                valuetype_id: "prefLabel",
                language_id: "en",
                value: listItemId,
                list_item_id: listItemId,
            },
        ],
        images: [],
        children: [],
        parent_id: null,
        depth: 0,
    };
}

function treeNode(listItemId: string): ReferenceSelectTreeNode {
    return {
        key: listItemId,
        label: listItemId,
        children: [],
        data: {
            children: [],
            display_value: listItemId,
            list_item_id: listItemId,
            list_item_values: [],
            sortorder: 0,
            uri: "",
        },
    };
}

const DrawerStub = {
    props: ["visible"],
    template: '<div v-if="visible"><slot name="header" /><slot /></div>',
};

function mountDrawer(
    selectedValues: ReferenceSelectSelectedValue[],
    isMultiValue: boolean,
): VueWrapper {
    return mount(ReferenceSelectBrowseDrawer, {
        props: {
            visible: true,
            fieldLabel: "Color",
            options: [treeNode("gold"), treeNode("red")],
            selectedValues,
            isMultiValue,
            preferredLanguageCode: "en",
            systemLanguageCode: "en",
        },
        global: {
            plugins: [[OpenVue, { theme: "none" }]],
            stubs: { Drawer: DrawerStub },
        },
    });
}

async function viewItem(wrapper: VueWrapper, listItemId: string) {
    wrapper.findComponent(Select).vm.$emit("update:modelValue", listItemId);
    await flushPromises();
}

async function clickButton(wrapper: VueWrapper, label: string) {
    const button = wrapper
        .findAll("button")
        .find((candidate) => candidate.text() === label);
    await button!.trigger("click");
}

enableAutoUnmount(afterEach);

describe("ReferenceSelectBrowseDrawer", () => {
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

    it("never changes the field while browsing", async () => {
        const wrapper = mountDrawer([{ id: "gold", label: "gold" }], true);
        await flushPromises();

        await viewItem(wrapper, "red");

        expect(wrapper.find(".item-title").text()).toBe("red");
        for (const event of ["use", "add", "remove", "clear"]) {
            expect(wrapper.emitted(event)).toBeUndefined();
        }
    });

    it("uses the item being viewed in a single-value field", async () => {
        const wrapper = mountDrawer([{ id: "gold", label: "gold" }], false);
        await flushPromises();
        await viewItem(wrapper, "red");

        await clickButton(wrapper, "Use “red”");

        expect(wrapper.emitted("use")).toEqual([["red"]]);
    });

    it("adds and removes the item being viewed in a multi-value field", async () => {
        const wrapper = mountDrawer([{ id: "gold", label: "gold" }], true);
        await flushPromises();

        await clickButton(wrapper, "Remove “gold”");
        await viewItem(wrapper, "red");
        await clickButton(wrapper, "Add “red”");

        expect(wrapper.emitted("remove")).toEqual([["gold"]]);
        expect(wrapper.emitted("add")).toEqual([["red"]]);
    });
});
