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
        currentLanguageCache().cache.set("label", "preferred label");

        gettext.current = "ar";
        expect(currentLanguageCache().languageCode).toBe("ar");
        expect(currentLanguageCache().cache.has("label")).toBe(false);
        currentLanguageCache().cache.set("label", "التسمية المفضلة");

        gettext.current = "en";
        expect(currentLanguageCache().languageCode).toBe("en");
        expect(currentLanguageCache().cache.get("label")).toBe(
            "preferred label",
        );
    });
});
