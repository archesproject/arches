import { describe, expect, it } from "vitest";

import {
    flattenBrowseOptions,
    getImageMetadata,
    getItemAltLabels,
    getItemNotes,
    isLocalListItemUri,
    matchesLanguage,
} from "@/arches_controlled_lists/datatypes/reference-select/utils.ts";

import type { ControlledListItem } from "@/arches_controlled_lists/types.ts";
import type { ReferenceSelectTreeNode } from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

function value(valuetype_id: string, language_id: string, text: string) {
    return {
        id: `${valuetype_id}-${language_id}-${text}`,
        valuetype_id,
        language_id,
        value: text,
        list_item_id: "item",
    };
}

function makeItem(values: ReturnType<typeof value>[]): ControlledListItem {
    return {
        id: "item",
        list_id: "list",
        uri: "http://vocab.getty.edu/aat/300311191",
        sortorder: 0,
        guide: false,
        values,
        images: [],
        children: [],
        parent_id: null,
        depth: 0,
    };
}

function treeNode(
    key: string,
    label: string,
    labels: string[],
    children: ReferenceSelectTreeNode[] = [],
): ReferenceSelectTreeNode {
    return {
        key,
        label,
        children,
        data: {
            children: [],
            display_value: label,
            list_item_id: key,
            list_item_values: labels.map((text) => ({
                id: text,
                language_id: "en",
                list_item_id: key,
                value: text,
                valuetype_id: "prefLabel",
            })),
            sortorder: 0,
            uri: "",
        },
    };
}

describe("matchesLanguage", () => {
    it("ignores region and capitalization", () => {
        expect(matchesLanguage("en-US", "en")).toBe(true);
        expect(matchesLanguage("EN", "en-gb")).toBe(true);
        expect(matchesLanguage("pt", "en")).toBe(false);
        expect(matchesLanguage(null, "en")).toBe(false);
    });
});

describe("flattenBrowseOptions", () => {
    it("lists items in display order with depth, parent and path", () => {
        const flat = flattenBrowseOptions([
            treeNode(
                "metallic",
                "metallic",
                ["metallic"],
                [treeNode("gold", "gold (color)", ["gold (color)", "ouro"])],
            ),
            treeNode("red", "red", ["red"]),
        ]);

        expect(flat.map((option) => option.id)).toEqual([
            "metallic",
            "gold",
            "red",
        ]);
        expect(flat[1]).toMatchObject({
            depth: 1,
            parentId: "metallic",
            path: ["metallic"],
            searchText: "gold (color) ouro",
        });
        expect(flat[2]).toMatchObject({ depth: 0, parentId: null, path: [] });
    });
});

describe("item value helpers", () => {
    const item = makeItem([
        value("prefLabel", "en", "gold (color)"),
        value("prefLabel", "pt", "ouro"),
        value("altLabel", "en", "golden"),
        value("altLabel", "pt", "dourado"),
        value("hiddenLabel", "en", "gold colour"),
        value("definition", "en", "A metallic yellow."),
        value("scopeNote", "en", "Use for colors resembling gold."),
        value("scopeNote", "pt", "Usar para cores douradas."),
    ]);

    it("returns notes in the UI language only, scope notes first", () => {
        expect(getItemNotes(item, "en").map((note) => note.value)).toEqual([
            "Use for colors resembling gold.",
            "A metallic yellow.",
        ]);
        expect(getItemNotes(item, "pt").map((note) => note.value)).toEqual([
            "Usar para cores douradas.",
        ]);
    });

    it("returns alternate labels in the UI language, without hidden labels", () => {
        expect(getItemAltLabels(item, "en").map((l) => l.value)).toEqual([
            "golden",
        ]);
    });
});

describe("getImageMetadata", () => {
    it("returns the metadata value in the UI language", () => {
        const image = {
            id: "image",
            list_item_id: "item",
            url: "/files/gold.jpg",
            metadata: [
                {
                    id: "1",
                    list_item_image_id: "image",
                    language_id: "pt",
                    metadata_type: "alt",
                    metadata_label: "Alternative text",
                    value: "Amostra dourada",
                },
                {
                    id: "2",
                    list_item_image_id: "image",
                    language_id: "en",
                    metadata_type: "alt",
                    metadata_label: "Alternative text",
                    value: "Gold sample",
                },
            ],
        };
        expect(getImageMetadata(image, "alt", "en")).toBe("Gold sample");
        expect(getImageMetadata(image, "title", "en")).toBe("");
    });
});

describe("isLocalListItemUri", () => {
    it("recognizes URIs generated by the Controlled List Manager", () => {
        expect(
            isLocalListItemUri(
                "http://localhost:8000/plugins/controlled-list-manager/item/abc",
            ),
        ).toBe(true);
        expect(isLocalListItemUri("http://vocab.getty.edu/aat/300311191")).toBe(
            false,
        );
    });
});
