import { useGettext } from "vue3-gettext";

/**
 * Returns the cache for the current interface language, creating it on first
 * use. The server localizes the responses these caches hold, such as widget
 * labels and display values, so a response fetched in one language must not
 * be reused after the interface switches to another.
 */
export function useLanguageScopedCache<Cache>(
    createCache: () => Cache,
): () => Cache {
    const gettext = useGettext();
    const cachesByLanguageCode = new Map<string, Cache>();

    return function currentLanguageCache(): Cache {
        const languageCode = gettext.current;
        if (!cachesByLanguageCode.has(languageCode)) {
            cachesByLanguageCode.set(languageCode, createCache());
        }
        return cachesByLanguageCode.get(languageCode)!;
    };
}
