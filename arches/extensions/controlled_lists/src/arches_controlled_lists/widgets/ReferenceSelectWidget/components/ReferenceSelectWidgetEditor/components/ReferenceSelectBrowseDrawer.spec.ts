import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import OpenVue from "openvue/config";
import Select from "openvue/select";
import ToggleSwitch from "openvue/toggleswitch";

import ReferenceSelectBrowseDrawer from "@/arches_controlled_lists/widgets/ReferenceSelectWidget/components/ReferenceSelectWidgetEditor/components/ReferenceSelectBrowseDrawer.vue";

import type { VueWrapper } from "@vue/test-utils";
import type { ControlledListItem } from "@/arches_controlled_lists/types.ts";
import type { ReferenceSelectTreeNode } from "@/arches_controlled_lists/datatypes/reference-select/types.ts";
import type { BrowseDrawerSelectedValue } from "@/arches_controlled_lists/widgets/ReferenceSelectWidget/components/ReferenceSelectWidgetEditor/components/ReferenceSelectBrowseDrawer.vue";

const interpolate = (text: string, params: Record<string, string> = {}) =>
    text.replace(/%\{(\w+)\}/g, (_, key) => params[key] ?? "");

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

const fetchItemDetails = vi.fn();
vi.mock(
    "@/arches_controlled_lists/stores/useReferenceSelectOptionsStore.ts",
    () => ({
        useReferenceSelectOptionsStore: () => ({ fetchItemDetails }),
    }),
);

function value(valuetype_id: string, language_id: string, text: string) {
    return {
        id: `${valuetype_id}-${language_id}-${text}`,
        valuetype_id,
        language_id,
        value: text,
        list_item_id: "",
    };
}

function listItem(
    id: string,
    values: ReturnType<typeof value>[],
    uri = `http://vocab.getty.edu/aat/${id}`,
): ControlledListItem {
    return {
        id,
        list_id: "colors",
        uri,
        sortorder: 0,
        guide: false,
        values,
        images: [],
        children: [],
        parent_id: null,
        depth: 0,
    };
}

const ITEMS: Record<string, ControlledListItem> = {
    metallic: listItem("metallic", [value("prefLabel", "en", "metallic")]),
    gold: listItem("gold", [
        value("prefLabel", "en", "gold (color)"),
        value("prefLabel", "pt", "ouro"),
        value("scopeNote", "en", "Yellowish colors resembling gold."),
        value("scopeNote", "pt", "Cores amareladas."),
    ]),
    red: listItem(
        "red",
        [value("prefLabel", "en", "red")],
        "http://localhost:8000/plugins/controlled-list-manager/item/red",
    ),
};

function treeNode(
    key: string,
    label: string,
    children: ReferenceSelectTreeNode[] = [],
    labels: [string, string, string][] = [],
): ReferenceSelectTreeNode {
    return {
        key,
        label,
        children,
        data: {
            children: [],
            display_value: label,
            list_item_id: key,
            list_item_values: labels.map(
                ([valuetype_id, language_id, text]) => ({
                    id: `${key}-${valuetype_id}-${language_id}`,
                    language_id,
                    list_item_id: key,
                    value: text,
                    valuetype_id,
                }),
            ),
            sortorder: 0,
            uri: "",
        },
    };
}

const OPTIONS = [
    treeNode("metallic", "metallic", [
        treeNode(
            "gold",
            "gold (color)",
            [],
            [
                ["prefLabel", "en", "gold (color)"],
                ["prefLabel", "pt", "ouro"],
                ["altLabel", "pt", "dourado claro"],
                ["altLabel", "en", "golden yellow"],
                ["hiddenLabel", "en", "gilt"],
            ],
        ),
    ]),
    treeNode("red", "red"),
];

// Renders the drawer's slots in place: openvue's Drawer teleports them.
const DrawerStub = {
    props: ["visible"],
    template: '<div v-if="visible"><slot name="header" /><slot /></div>',
};

function mountDrawer(
    selectedValues: BrowseDrawerSelectedValue[],
    isMultiValue = false,
    options: ReferenceSelectTreeNode[] = OPTIONS,
): VueWrapper {
    return mount(ReferenceSelectBrowseDrawer, {
        props: {
            visible: true,
            fieldLabel: "Color",
            options,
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

function buttonLabelled(wrapper: VueWrapper, text: string) {
    const button = wrapper
        .findAll("button")
        .find((candidate) => candidate.text().includes(text));
    if (!button) {
        throw new Error(`No button labelled "${text}"`);
    }
    return button;
}

// The dropdown's list is teleported to <body>; unmount between tests.
enableAutoUnmount(afterEach);

describe("ReferenceSelectBrowseDrawer", () => {
    beforeEach(() => {
        fetchItemDetails.mockReset();
        fetchItemDetails.mockImplementation((itemId: string) =>
            Promise.resolve({
                listId: "colors",
                listName: "Color",
                ancestors: itemId === "gold" ? [ITEMS.metallic] : [],
                item:
                    ITEMS[itemId] ??
                    listItem(itemId, [value("prefLabel", "en", itemId)]),
            }),
        );
        vi.stubGlobal(
            "matchMedia",
            vi.fn().mockReturnValue({
                matches: false,
                addEventListener: vi.fn(),
                removeEventListener: vi.fn(),
            }),
        );
    });

    it("opens on the value in the field and shows its details", async () => {
        const wrapper = mountDrawer([{ id: "gold", label: "gold (color)" }]);
        await flushPromises();

        expect(fetchItemDetails).toHaveBeenCalledWith("gold");
        expect(wrapper.find(".item-title").text()).toBe("gold (color)");
        expect(wrapper.find(".breadcrumbs").text()).toContain("metallic");
        // Labels in other languages are not shown.
        expect(wrapper.text()).not.toContain("ouro");
        expect(wrapper.find(".source-link").attributes("href")).toBe(
            "http://vocab.getty.edu/aat/gold",
        );
    });

    it("opens on the first list item when the field is empty", async () => {
        mountDrawer([]);
        await flushPromises();

        expect(fetchItemDetails).toHaveBeenCalledWith("metallic");
    });

    it("shows notes in the UI language only", async () => {
        const wrapper = mountDrawer([{ id: "gold", label: "gold (color)" }]);
        await flushPromises();

        expect(wrapper.text()).toContain("Yellowish colors resembling gold.");
        expect(wrapper.text()).not.toContain("Cores amareladas.");
    });

    it("says when an item has no external identifier", async () => {
        const wrapper = mountDrawer([{ id: "red", label: "red" }]);
        await flushPromises();

        expect(wrapper.find(".source-link").exists()).toBe(false);
        expect(wrapper.text()).toContain("Local list item only");
    });

    it("shows an error when the details cannot be loaded", async () => {
        fetchItemDetails.mockRejectedValue(new Error("boom"));
        const wrapper = mountDrawer([]);
        await flushPromises();

        expect(wrapper.text()).toContain("could not be loaded");
    });

    it("flags a value that is no longer in the list", async () => {
        const wrapper = mountDrawer(
            [{ id: "removed-item", label: "Brassy Yellow" }],
            true,
        );
        await flushPromises();

        expect(wrapper.find(".not-in-list").text()).toContain("Brassy Yellow");
        expect(wrapper.find(".not-in-list").text()).toContain("not in list");
    });

    it("closes on Escape from the dropdown when its list is closed", async () => {
        const wrapper = mountDrawer([{ id: "gold", label: "gold (color)" }]);
        await flushPromises();
        const select = wrapper.findComponent(Select);

        select.vm.$emit("show");
        await select.trigger("keydown", { key: "Escape" });
        expect(wrapper.emitted("update:visible")).toBeUndefined();

        select.vm.$emit("hide");
        await select.trigger("keydown", { key: "Escape" });
        expect(wrapper.emitted("update:visible")).toEqual([[false]]);
    });

    describe("search hints", () => {
        // Opens the dropdown's list and searches it.
        async function search(wrapper: VueWrapper, text: string) {
            const select = wrapper.findComponent(Select);
            (select.vm as unknown as { show: () => void }).show();
            await flushPromises();
            select.vm.$emit("filter", { value: text });
            await flushPromises();
        }

        function optionRow(label: string) {
            return [...document.body.querySelectorAll(".picker-option")].find(
                (row) =>
                    row
                        .querySelector(".picker-option-label")
                        ?.textContent?.trim() === label,
            );
        }

        it("shows the alternate label that matched", async () => {
            const wrapper = mountDrawer([]);
            await flushPromises();
            await search(wrapper, "golden");

            const match = optionRow("gold (color)")!.querySelector(
                ".picker-option-match",
            )!;
            expect(match.textContent).toContain("Also called:");
            expect(match.textContent).toContain("golden yellow");
            expect(match.querySelector("mark")!.textContent).toBe("golden");
            expect(match.querySelector(".picker-option-language")).toBeNull();
        });

        it("shows another language's label with its language code", async () => {
            const wrapper = mountDrawer([]);
            await flushPromises();
            await search(wrapper, "ouro");

            const match = optionRow("gold (color)")!.querySelector(
                ".picker-option-match",
            )!;
            expect(match.textContent).toContain("ouro");
            expect(
                match.querySelector(".picker-option-language")!.textContent,
            ).toContain("pt");
        });

        it("prefers a label in the current language", async () => {
            const wrapper = mountDrawer([]);
            await flushPromises();
            // Matches both "dourado claro" (pt) and "golden yellow" (en).
            await search(wrapper, "l");

            const row = optionRow("gold (color)")!;
            // The displayed name itself contains "l", so no hint is needed.
            expect(row.querySelector(".picker-option-match")).toBeNull();

            await search(wrapper, "low");
            expect(
                optionRow("gold (color)")!.querySelector(
                    ".picker-option-match",
                )!.textContent,
            ).toContain("golden yellow");
        });

        it("highlights the match in the item name without a hint", async () => {
            const wrapper = mountDrawer([]);
            await flushPromises();
            await search(wrapper, "gold");

            const row = optionRow("gold (color)")!;
            expect(
                row.querySelector(".picker-option-label mark")!.textContent,
            ).toBe("gold");
            expect(row.querySelector(".picker-option-match")).toBeNull();
        });

        it("adds a second line only when there is something to show", async () => {
            const wrapper = mountDrawer([]);
            await flushPromises();
            await search(wrapper, "e");

            // A top-level item that matched on its name: one line.
            const red = optionRow("red")!;
            expect(red.classList).not.toContain("two-line");
            expect(red.querySelector(".picker-option-detail")).toBeNull();

            // An item with parents: its path on the second line.
            const gold = optionRow("gold (color)")!;
            expect(gold.classList).toContain("two-line");
            expect(
                gold.querySelector(".picker-option-path")!.textContent,
            ).toContain("metallic");
        });

        it("never shows hidden labels", async () => {
            const wrapper = mountDrawer([]);
            await flushPromises();
            await search(wrapper, "gilt");

            expect(
                optionRow("gold (color)")!.querySelector(
                    ".picker-option-match",
                ),
            ).toBeNull();
        });

        it("clears the search with the button in the search box", async () => {
            const wrapper = mountDrawer([]);
            await flushPromises();
            const select = wrapper.findComponent(Select);
            (select.vm as unknown as { show: () => void }).show();
            await flushPromises();

            const input =
                document.body.querySelector<HTMLInputElement>(
                    ".p-select-filter",
                )!;
            expect(document.body.querySelector(".filter-clear")).toBeNull();

            input.value = "golden";
            input.dispatchEvent(new Event("input"));
            await flushPromises();
            expect(optionRow("gold (color)")).toBeDefined();
            expect(optionRow("red")).toBeUndefined();

            document.body
                .querySelector<HTMLButtonElement>(".filter-clear")!
                .click();
            await flushPromises();

            expect(input.value).toBe("");
            expect(document.activeElement).toBe(input);
            expect(optionRow("red")).toBeDefined();
            expect(document.body.querySelector(".filter-clear")).toBeNull();
            expect(document.body.querySelector("mark")).toBeNull();
        });

        it("gives every row the same height in long lists", async () => {
            const many = Array.from({ length: 201 }, (_, index) =>
                treeNode(`item-${index}`, `item ${index}`),
            );
            const wrapper = mountDrawer([], false, many);
            await flushPromises();
            const select = wrapper.findComponent(Select);

            expect(select.props("virtualScrollerOptions")).toEqual({
                itemSize: 30,
            });
            // Without opening the list: its virtual scroller can't render in jsdom.
            select.vm.$emit("filter", { value: "item" });
            await flushPromises();
            expect(select.props("virtualScrollerOptions")).toEqual({
                itemSize: 48,
            });
            expect(
                (select.props("pt") as { option: { style: object } }).option
                    .style,
            ).toMatchObject({ blockSize: "48px" });
        });
    });

    describe("recently viewed", () => {
        async function view(wrapper: VueWrapper, itemId: string) {
            wrapper.findComponent(Select).vm.$emit("update:modelValue", itemId);
            await flushPromises();
        }

        it("appears once a second item has been viewed", async () => {
            const wrapper = mountDrawer([
                { id: "gold", label: "gold (color)" },
            ]);
            await flushPromises();
            expect(wrapper.find(".recently-viewed").exists()).toBe(false);

            await view(wrapper, "red");

            const links = wrapper.find(".recently-viewed");
            expect(links.text()).toContain("gold (color)");
            expect(links.find('[aria-current="true"]').text()).toBe("red");
            expect(
                links.findAll(".recently-viewed-link").map((l) => l.text()),
            ).toEqual(["gold (color)"]);
        });

        it("switches back to an item when its link is clicked", async () => {
            const wrapper = mountDrawer([
                { id: "gold", label: "gold (color)" },
            ]);
            await flushPromises();
            await view(wrapper, "red");

            await wrapper.find(".recently-viewed-link").trigger("click");
            await flushPromises();

            expect(wrapper.find(".item-title").text()).toBe("gold (color)");
            expect(
                wrapper.find('.recently-viewed [aria-current="true"]').text(),
            ).toBe("gold (color)");
        });

        it("keeps items in the order first viewed", async () => {
            const wrapper = mountDrawer([
                { id: "gold", label: "gold (color)" },
            ]);
            await flushPromises();
            await view(wrapper, "red");
            await view(wrapper, "metallic");
            await view(wrapper, "gold");

            const labels = wrapper
                .findAll(
                    ".recently-viewed .recently-viewed-link, .recently-viewed [aria-current]",
                )
                .map((element) => element.text());
            expect(labels).toEqual(["gold (color)", "red", "metallic"]);
        });

        it("drops the first item when more than six have been viewed", async () => {
            const items = Array.from({ length: 7 }, (_, index) =>
                treeNode(`item-${index + 1}`, `item ${index + 1}`),
            );
            const wrapper = mountDrawer([], false, items);
            await flushPromises();
            for (let index = 2; index <= 7; index++) {
                await view(wrapper, `item-${index}`);
            }

            const labels = wrapper
                .findAll(
                    ".recently-viewed .recently-viewed-link, .recently-viewed [aria-current]",
                )
                .map((element) => element.text());
            expect(labels).toEqual([
                "item 2",
                "item 3",
                "item 4",
                "item 5",
                "item 6",
                "item 7",
            ]);
        });

        it("starts over when the drawer is opened again", async () => {
            const wrapper = mountDrawer([
                { id: "gold", label: "gold (color)" },
            ]);
            await flushPromises();
            await view(wrapper, "red");
            expect(wrapper.find(".recently-viewed").exists()).toBe(true);

            await wrapper.setProps({ visible: false });
            await wrapper.setProps({ visible: true });
            await flushPromises();

            expect(wrapper.find(".recently-viewed").exists()).toBe(false);
        });
    });

    describe("single-value fields", () => {
        it("has no Show only selected values toggle", async () => {
            const wrapper = mountDrawer([
                { id: "gold", label: "gold (color)" },
            ]);
            await flushPromises();

            expect(wrapper.find(".selected-only-toggle").exists()).toBe(false);
        });

        it("uses the item being viewed", async () => {
            const wrapper = mountDrawer([
                { id: "gold", label: "gold (color)" },
            ]);
            await flushPromises();
            wrapper.findComponent(Select).vm.$emit("update:modelValue", "red");
            await flushPromises();

            await buttonLabelled(wrapper, "Use “red”").trigger("click");

            expect(wrapper.emitted("use")).toEqual([["red"]]);
        });

        it("disables Use for the item already in the field", async () => {
            const wrapper = mountDrawer([
                { id: "gold", label: "gold (color)" },
            ]);
            await flushPromises();

            const button = buttonLabelled(wrapper, "Currently selected");
            expect(button.attributes("disabled")).toBeDefined();
        });

        it("clears the field", async () => {
            const wrapper = mountDrawer([
                { id: "gold", label: "gold (color)" },
            ]);
            await flushPromises();

            await buttonLabelled(wrapper, "Clear field").trigger("click");

            expect(wrapper.emitted("clear")).toHaveLength(1);
        });
    });

    describe("multi-value fields", () => {
        const selected = [
            { id: "gold", label: "gold (color)" },
            { id: "red", label: "red" },
        ];

        it("removes the item being viewed when it is in the field", async () => {
            const wrapper = mountDrawer(selected, true);
            await flushPromises();

            await buttonLabelled(wrapper, "Remove “gold (color)”").trigger(
                "click",
            );

            expect(wrapper.emitted("remove")).toEqual([["gold"]]);
        });

        it("adds the item being viewed when it is not in the field", async () => {
            const wrapper = mountDrawer(selected, true);
            await flushPromises();
            wrapper
                .findComponent(Select)
                .vm.$emit("update:modelValue", "metallic");
            await flushPromises();

            await buttonLabelled(wrapper, "Add “metallic”").trigger("click");

            expect(wrapper.emitted("add")).toEqual([["metallic"]]);
        });

        it("removes the value being viewed with its chip's remove button", async () => {
            const wrapper = mountDrawer(selected, true);
            await flushPromises();

            await wrapper
                .find('[aria-label="Remove gold (color)"]')
                .trigger("click");

            expect(wrapper.emitted("remove")).toEqual([["gold"]]);
        });

        it("disables the remove button on chips that aren't being viewed", async () => {
            const wrapper = mountDrawer(selected, true);
            await flushPromises();

            const otherChip = wrapper.find('[aria-label="Remove red"]');
            expect(otherChip.attributes("disabled")).toBeDefined();
            expect(otherChip.classes()).toContain("inactive");
            const redLabel = wrapper
                .findAll(".chip-label")
                .find((label) => label.text() === "red")!;
            await redLabel.trigger("click");
            await flushPromises();

            expect(
                wrapper
                    .find('[aria-label="Remove red"]')
                    .attributes("disabled"),
            ).toBeUndefined();
        });

        it("keeps the remove button on a value that is no longer in the list", async () => {
            const wrapper = mountDrawer(
                [...selected, { id: "removed-item", label: "Brassy Yellow" }],
                true,
            );
            await flushPromises();

            await wrapper
                .find('[aria-label="Remove Brassy Yellow"]')
                .trigger("click");

            expect(wrapper.emitted("remove")).toEqual([["removed-item"]]);
        });

        it("limits the dropdown to the field's values with the toggle under it", async () => {
            const wrapper = mountDrawer(selected, true);
            await flushPromises();
            const select = wrapper.findComponent(Select);
            expect(select.props("options")).toHaveLength(3);
            expect(wrapper.find(".selected-only-toggle").text()).toContain(
                "Show only selected values (2)",
            );

            wrapper
                .findComponent(ToggleSwitch)
                .vm.$emit("update:modelValue", true);
            await flushPromises();

            expect(
                (select.props("options") as { id: string }[]).map(
                    (option) => option.id,
                ),
            ).toEqual(["gold", "red"]);
        });

        it("disables the toggle when the field has no values", async () => {
            const wrapper = mountDrawer([], true);
            await flushPromises();

            expect(wrapper.findComponent(ToggleSwitch).props("disabled")).toBe(
                true,
            );
        });
    });
});
