import { describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import OpenVue from "openvue/config";

import ReferenceCheckboxWidgetEditor from "@/arches_controlled_lists/widgets/ReferenceCheckboxWidget/components/ReferenceCheckboxWidgetEditor.vue";

import type {
    ReferenceSelectAliasedNodeData,
    ReferenceSelectLabel,
    ReferenceSelectNodeValue,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";
import type { ReferenceCheckboxCardXNodeXWidgetData } from "@/arches_controlled_lists/widgets/ReferenceCheckboxWidget/types.ts";

vi.mock("vue3-gettext", () => ({
    useGettext: () => ({
        $gettext: (text: string) => text,
        current: "en",
    }),
}));

const fetchWidgetOptions = vi.fn();

vi.mock(
    "@/arches_controlled_lists/stores/useReferenceSelectOptionsStore.ts",
    () => ({
        useReferenceSelectOptionsStore: () => ({ fetchWidgetOptions }),
    }),
);

function value(
    listItemId: string,
    valueType: string,
    languageCode: string,
    text: string,
): ReferenceSelectLabel {
    return {
        id: `${listItemId}-${valueType}-${languageCode}`,
        language_id: languageCode,
        list_item_id: listItemId,
        value: text,
        valuetype_id: valueType,
    };
}

function option(listItemId: string, notes: ReferenceSelectLabel[] = []) {
    return {
        list_item_id: listItemId,
        display_value: listItemId,
        guide: false,
        list_item_values: [value(listItemId, "prefLabel", "en", listItemId)],
        note_values: notes,
        sortorder: 0,
        uri: `http://example.org/${listItemId}`,
        children: [],
    };
}

function nodeValue(listItemId: string): ReferenceSelectNodeValue {
    return {
        list_id: "colors",
        labels: [value(listItemId, "prefLabel", "en", listItemId)],
        uri: `http://example.org/${listItemId}`,
    };
}

async function mountEditor(
    values: ReferenceSelectNodeValue[],
    { multiValue = true, labelValueType = "" } = {},
) {
    const wrapper = mount(ReferenceCheckboxWidgetEditor, {
        props: {
            cardXNodeXWidgetData: {
                config: { labelValueType },
                label: "Color",
                node: {
                    alias: "color",
                    config: { controlledList: "colors", multiValue },
                },
            } as ReferenceCheckboxCardXNodeXWidgetData,
            aliasedNodeData: {
                node_value: values,
                display_value: "",
                details: [],
            },
            graphSlug: "graph",
            nodeAlias: "color",
            systemLanguageCode: "en",
        },
        global: {
            plugins: [[OpenVue, { theme: "none" }]],
            mocks: { $gettext: (text: string) => text },
        },
    });
    await flushPromises();
    return wrapper;
}

function emittedListItemIds(wrapper: Awaited<ReturnType<typeof mountEditor>>) {
    const emitted = wrapper.emitted("update:aliasedNodeData")!.at(-1)![0];
    return (emitted as ReferenceSelectAliasedNodeData).node_value?.map(
        (item) => item.labels[0].list_item_id,
    );
}

describe("ReferenceCheckboxWidgetEditor", () => {
    it("keeps a stored value whose item has left the list", async () => {
        fetchWidgetOptions.mockResolvedValue([option("gold"), option("red")]);
        const wrapper = await mountEditor([
            nodeValue("removed"),
            nodeValue("gold"),
        ]);

        await wrapper.find("input[id$='-red']").setValue(true);

        expect(emittedListItemIds(wrapper)).toEqual(["removed", "gold", "red"]);
    });

    it("clears a single value", async () => {
        fetchWidgetOptions.mockResolvedValue([option("gold"), option("red")]);
        const wrapper = await mountEditor([nodeValue("gold")], {
            multiValue: false,
        });

        await wrapper.find("button").trigger("click");

        expect(emittedListItemIds(wrapper)).toBeUndefined();
    });

    it("labels items with the note in the interface language", async () => {
        fetchWidgetOptions.mockResolvedValue([
            option("gold", [
                value("gold", "definition", "pt", "Uma cor"),
                value("gold", "definition", "en", "A colour"),
            ]),
            option("red", [value("red", "definition", "pt", "Vermelho")]),
        ]);
        const wrapper = await mountEditor([], {
            labelValueType: "definition",
        });

        expect(fetchWidgetOptions).toHaveBeenLastCalledWith(
            "graph",
            "color",
            true,
        );
        expect(wrapper.findAll("label").map((label) => label.text())).toEqual([
            "A colour",
            "red",
        ]);
    });
});
