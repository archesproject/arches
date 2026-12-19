import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";

import OpenVue from "openvue/config";
import Button from "openvue/button";
import MultiSelect from "openvue/multiselect";
import ToggleSwitch from "openvue/toggleswitch";

import ExportList from "@/arches_controlled_lists/components/misc/ExportList.vue";
import { exportList } from "@/arches_controlled_lists/api.ts";

import type { VueWrapper } from "@vue/test-utils";
import type { TreeNode } from "openvue/treenode";

const { addToast } = vi.hoisted(() => ({ addToast: vi.fn() }));

vi.mock("@/arches_controlled_lists/api.ts", () => ({
    exportList: vi.fn(),
}));

vi.mock("openvue/usetoast", () => ({
    useToast: () => ({ add: addToast }),
}));

const FIRST_LIST_ID = "11111111-1111-1111-1111-111111111111";
const SECOND_LIST_ID = "22222222-2222-2222-2222-222222222222";
const LISTS: TreeNode[] = [
    { key: FIRST_LIST_ID, data: { id: FIRST_LIST_ID, name: "First list" } },
    { key: SECOND_LIST_ID, data: { id: SECOND_LIST_ID, name: "Second list" } },
];

const mockedExportList = vi.mocked(exportList);
let downloadedFileNames: string[] = [];

async function mountExportList(
    initialSelectedListId: string | null = null,
): Promise<VueWrapper> {
    const wrapper = mount(ExportList, {
        props: { lists: LISTS, initialSelectedListId },
        global: {
            plugins: [[OpenVue, { theme: "none" }]],
            stubs: { teleport: true },
        },
    });
    // The dialog's portal renders its content only after it has mounted.
    await flushPromises();
    return wrapper;
}

async function selectLists(
    wrapper: VueWrapper,
    listIds: string[],
): Promise<void> {
    wrapper.findComponent(MultiSelect).vm.$emit("update:modelValue", listIds);
    await flushPromises();
}

async function turnOnSeparateFiles(wrapper: VueWrapper): Promise<void> {
    wrapper.findComponent(ToggleSwitch).vm.$emit("update:modelValue", true);
    await flushPromises();
}

async function clickExport(wrapper: VueWrapper): Promise<void> {
    const exportButton = wrapper
        .findAllComponents(Button)
        .find((button) => button.text() === "Export");
    await exportButton!.trigger("click");
    await flushPromises();
}

describe("ExportList", () => {
    beforeEach(() => {
        downloadedFileNames = [];
        URL.createObjectURL = vi.fn(() => "blob:export");
        vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(
            function (this: HTMLAnchorElement) {
                downloadedFileNames.push(this.getAttribute("download")!);
            },
        );
        mockedExportList.mockResolvedValue({
            blob: new Blob(["<rdf />"]),
            filename: "first_list.xml",
        });
    });

    afterEach(() => {
        vi.restoreAllMocks();
        mockedExportList.mockReset();
        addToast.mockReset();
    });

    describe("separate files toggle", () => {
        it("is hidden when one list is selected", async () => {
            const wrapper = await mountExportList(FIRST_LIST_ID);

            expect(wrapper.findComponent(ToggleSwitch).exists()).toBe(false);
        });

        it("is shown with a matching label when several lists are selected", async () => {
            const wrapper = await mountExportList();

            await selectLists(wrapper, [FIRST_LIST_ID, SECOND_LIST_ID]);

            const toggleInput = wrapper
                .findComponent(ToggleSwitch)
                .get("input");
            expect(toggleInput.attributes("id")).toBe("export-separate-files");
            expect(
                wrapper.get('label[for="export-separate-files"]').text(),
            ).toContain("separate file");
        });
    });

    describe("exporting", () => {
        it("requests a single file and downloads it as .xml for one list", async () => {
            const wrapper = await mountExportList(FIRST_LIST_ID);

            await clickExport(wrapper);

            expect(mockedExportList).toHaveBeenCalledWith(
                [FIRST_LIST_ID],
                false,
            );
            expect(downloadedFileNames).toEqual(["first_list.xml"]);
            expect(wrapper.emitted("exported")).toEqual([[]]);
        });

        it("requests a single file when several lists are selected without the toggle", async () => {
            const wrapper = await mountExportList();
            await selectLists(wrapper, [FIRST_LIST_ID, SECOND_LIST_ID]);

            await clickExport(wrapper);

            expect(mockedExportList).toHaveBeenCalledWith(
                [FIRST_LIST_ID, SECOND_LIST_ID],
                false,
            );
        });

        it("requests separate files and downloads a .zip when the toggle is on", async () => {
            mockedExportList.mockResolvedValue({
                blob: new Blob(["zip"]),
                filename: "arches_controlled_lists.zip",
            });
            const wrapper = await mountExportList();
            await selectLists(wrapper, [FIRST_LIST_ID, SECOND_LIST_ID]);
            await turnOnSeparateFiles(wrapper);

            await clickExport(wrapper);

            expect(mockedExportList).toHaveBeenCalledWith(
                [FIRST_LIST_ID, SECOND_LIST_ID],
                true,
            );
            expect(downloadedFileNames).toEqual([
                "arches_controlled_lists.zip",
            ]);
        });

        it("stops requesting separate files when the selection drops to one list", async () => {
            const wrapper = await mountExportList();
            await selectLists(wrapper, [FIRST_LIST_ID, SECOND_LIST_ID]);
            await turnOnSeparateFiles(wrapper);
            await selectLists(wrapper, [FIRST_LIST_ID]);

            await clickExport(wrapper);

            expect(mockedExportList).toHaveBeenCalledWith(
                [FIRST_LIST_ID],
                false,
            );
            expect(downloadedFileNames).toEqual(["first_list.xml"]);
        });

        it("adds the .zip extension to a sanitized custom filename", async () => {
            const wrapper = await mountExportList();
            await selectLists(wrapper, [FIRST_LIST_ID, SECOND_LIST_ID]);
            await turnOnSeparateFiles(wrapper);
            await wrapper.get("#export-list-filename").setValue("my export");

            await clickExport(wrapper);

            expect(downloadedFileNames).toEqual(["my_export.zip"]);
        });

        it("shows an error toast and does not download when the export fails", async () => {
            mockedExportList.mockRejectedValue(new Error("Server error"));
            const wrapper = await mountExportList(FIRST_LIST_ID);

            await clickExport(wrapper);

            expect(addToast).toHaveBeenCalledWith(
                expect.objectContaining({ detail: "Server error" }),
            );
            expect(downloadedFileNames).toEqual([]);
            expect(wrapper.emitted("exported")).toBeUndefined();
        });
    });
});
