import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";

import ReferenceSelectWidgetViewer from "@/arches_controlled_lists/widgets/ReferenceSelectWidget/components/ReferenceSelectWidgetViewer.vue";

const preferredLabelType = {
    list_id: "label-types",
    uri: "http://www.w3.org/2004/02/skos/core#prefLabel",
    labels: [
        {
            id: "english-label",
            language_id: "en",
            list_item_id: "preferred-label",
            value: "preferred label",
            valuetype_id: "prefLabel",
        },
        {
            id: "arabic-label",
            language_id: "ar",
            list_item_id: "preferred-label",
            value: "التسمية المفضلة",
            valuetype_id: "prefLabel",
        },
    ],
};

describe("ReferenceSelectWidgetViewer", () => {
    it("shows the label in the current interface language", async () => {
        const wrapper = mount(ReferenceSelectWidgetViewer, {
            props: {
                aliasedNodeData: {
                    node_value: [preferredLabelType],
                    display_value: "preferred label",
                    details: [],
                },
                preferredLanguageCode: "ar",
                systemLanguageCode: "en",
            },
        });

        expect(wrapper.text()).toBe("التسمية المفضلة");

        await wrapper.setProps({ preferredLanguageCode: "en" });

        expect(wrapper.text()).toBe("preferred label");
    });

    it("falls back to the display value when there are no stored labels", () => {
        const wrapper = mount(ReferenceSelectWidgetViewer, {
            props: {
                aliasedNodeData: {
                    node_value: null,
                    display_value: "preferred label",
                    details: [],
                },
                preferredLanguageCode: "ar",
                systemLanguageCode: "en",
            },
        });

        expect(wrapper.text()).toBe("preferred label");
    });
});
