import { describe, expect, it } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import OpenVue from "openvue/config";

import RichTextEditor from "@/arches_vue_components/widgets/RichTextWidget/components/RichTextWidgetEditor/components/RichTextEditor/RichTextEditor.vue";

import type { DOMWrapper, VueWrapper } from "@vue/test-utils";

function mountEditor(modelValue: string): VueWrapper {
    return mount(RichTextEditor, {
        props: { modelValue, label: "Description" },
        global: { plugins: [[OpenVue, { theme: "none" }]] },
    });
}

function getButton(wrapper: VueWrapper, label: string): DOMWrapper<Element> {
    return wrapper.get(`button[aria-label="${label}"]`);
}

function getLastEmittedValue(wrapper: VueWrapper): string {
    return wrapper.emitted<string[]>("update:modelValue")!.at(-1)![0];
}

describe("RichTextEditor", () => {
    it("empty content shows '' rather than an empty paragraph", async () => {
        const wrapper = mountEditor("Insert text");
        await wrapper.get("textarea").setValue("");
        expect(getLastEmittedValue(wrapper)).toBe("");
    });

    it("applies a link when Enter is pressed in the link popup", async () => {
        const wrapper = mountEditor("");

        await getButton(wrapper, "Link").trigger("click");
        await flushPromises();

        const input = document.body.querySelector<HTMLInputElement>(
            'input[aria-label="Link URL"]',
        )!;
        input.value = "https://www.archesproject.org/";
        input.dispatchEvent(new Event("input"));
        input.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
        await flushPromises();

        expect(getLastEmittedValue(wrapper)).toBe(
            '<p><a href="https://www.archesproject.org/">https://www.archesproject.org/</a></p>',
        );
    });

    it("undo button reverts changes", async () => {
        const wrapper = mountEditor("<p>Test String</p>");
        await getButton(wrapper, "Insert horizontal line").trigger("click");
        expect(getLastEmittedValue(wrapper)).toBe("<hr><p>Test String</p>");

        await getButton(wrapper, "Undo").trigger("click");
        expect(getLastEmittedValue(wrapper)).toBe("<p>Test String</p>");
    });

    it("leaves source mode when the value changes from outside", async () => {
        const wrapper = mountEditor("<p>First</p>");
        const source = getButton(wrapper, "Source");

        await source.trigger("click");
        expect(source.attributes("aria-pressed")).toBe("true");

        await wrapper.setProps({ modelValue: "<p>Updated</p>" });

        expect(source.attributes("aria-pressed")).toBe("false");
    });
});
