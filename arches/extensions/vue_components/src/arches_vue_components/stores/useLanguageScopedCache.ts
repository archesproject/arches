import { useGettext } from "vue3-gettext";

export interface LanguageScopedCache<Cache> {
    languageCode: string;
    cache: Cache;
}

/**
 * Returns the cache for the current interface language (or for the given
 * language), creating it on first use, with that language's code. The server localizes the responses these
 * caches hold, such as widget labels and display values, so a response fetched
 * in one language must not be reused after the interface switches to another.
 * Requests that fill the cache should be made in the returned language, since
 * the page's URL prefix (`<html lang>`) can lag behind the interface language.
 */
export function useLanguageScopedCache<Cache>(
    createCache: () => Cache,
): (languageCode?: string) => LanguageScopedCache<Cache> {
    const gettext = useGettext();
    const cachesByLanguageCode = new Map<string, Cache>();

    return function currentLanguageCache(
        languageCode: string = gettext.current,
    ): LanguageScopedCache<Cache> {
        if (!cachesByLanguageCode.has(languageCode)) {
            cachesByLanguageCode.set(languageCode, createCache());
        }
        return {
            languageCode,
            cache: cachesByLanguageCode.get(languageCode)!,
        };
    };
}
