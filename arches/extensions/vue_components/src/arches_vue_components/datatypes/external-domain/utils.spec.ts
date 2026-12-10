import { describe, expect, it } from "vitest";

import { buildExternalDomainAliasedNodeData } from "@/arches_vue_components/datatypes/external-domain/utils.ts";

const USER_OPTIONS = [
    { id: 1, text: "admin" },
    { id: 2, text: "anonymous" },
];

describe("buildExternalDomainAliasedNodeData", () => {
    it("matches numeric option ids against string node values", () => {
        expect(
            buildExternalDomainAliasedNodeData("2", USER_OPTIONS).display_value,
        ).toBe("anonymous");
    });

    it("falls back to the raw value when no option matches", () => {
        expect(
            buildExternalDomainAliasedNodeData(99, USER_OPTIONS).display_value,
        ).toBe("99");
    });
});
