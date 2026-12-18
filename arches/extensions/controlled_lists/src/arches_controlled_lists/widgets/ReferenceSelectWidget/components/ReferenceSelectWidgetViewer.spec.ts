import { describe, expect, it } from "vitest";
import { mount } from "@vue/test-utils";

import ReferenceSelectWidgetViewer from "@/arches_controlled_lists/widgets/ReferenceSelectWidget/components/ReferenceSelectWidgetViewer.vue";

function buildLabel(languageCode: string, value: string) {
    return {
        id: `${languageCode}-label`,
        language_id: languageCode,
        list_item_id: "preferred-label",
        value: value,
        valuetype_id: "prefLabel",
    };
}

const preferredLabelType = {
    list_id: "label-types",
    uri: "http://www.w3.org/2004/02/skos/core#prefLabel",
    labels: [
        buildLabel("en", "preferred label"),
        buildLabel("ar", "التسمية المفضلة"),
        buildLabel("fr", "libellé préféré"),
    ],
};

function mountViewer(preferredLanguageCode: string, displayValue: string) {
    return mount(ReferenceSelectWidgetViewer, {
        props: {
            aliasedNodeData: {
                node_value: [preferredLabelType],
                display_value: displayValue,
                details: [],
            },
            preferredLanguageCode: preferredLanguageCode,
        },
    });
}

describe("ReferenceSelectWidgetViewer", () => {
    it("shows the label in the current interface language", async () => {
        const wrapper = mountViewer("ar", "preferred label");

        expect(wrapper.text()).toBe("التسمية المفضلة");

        await wrapper.setProps({ preferredLanguageCode: "en" });

        expect(wrapper.text()).toBe("preferred label");
    });

    it("keeps the server's display value when the language has no label", () => {
        const wrapper = mountViewer("de", "preferred label");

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
            },
        });

        expect(wrapper.text()).toBe("preferred label");
    });
});
