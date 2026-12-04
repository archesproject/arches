import { describe, expect, it, vi } from "vitest";

import { useLanguageScopedCache } from "@/arches_vue_components/stores/useLanguageScopedCache.ts";

const gettext = vi.hoisted(() => ({ current: "en" }));

vi.mock("vue3-gettext", () => ({
    useGettext: () => gettext,
}));

describe("useLanguageScopedCache", () => {
    it("keeps a separate cache for each interface language", () => {
        gettext.current = "en";
        const currentLanguageCache = useLanguageScopedCache(
            () => new Map<string, string>(),
        );
        currentLanguageCache().set("label", "preferred label");

        gettext.current = "ar";
        expect(currentLanguageCache().has("label")).toBe(false);
        currentLanguageCache().set("label", "التسمية المفضلة");

        gettext.current = "en";
        expect(currentLanguageCache().get("label")).toBe("preferred label");
    });
});
