import $ from "jquery";
import arches from "arches";
import "select-woo";

const language = {
    errorLoading: () => arches.translations.selectWooErrorLoading,
    inputTooLong: ({ input, maximum }) =>
        arches.translations.selectWooInputTooLong(input.length - maximum),
    inputTooShort: ({ input, minimum }) =>
        arches.translations.selectWooInputTooShort(minimum - input.length),
    loadingMore: () => arches.translations.selectWooLoadingMore,
    maximumSelected: ({ maximum }) =>
        arches.translations.selectWooMaximumSelected(maximum),
    noResults: () => arches.translations.selectWooNoResults,
    searching: () => arches.translations.selectWooSearching,
};

function localizeSelect(plugin) {
    function localizedSelect(options, ...args) {
        if (typeof options === "string" || options?.language != null) {
            return plugin.call(this, options, ...args);
        }
        return this.each(function () {
            const element = $(this);
            const explicitLanguage =
                element.data("language") != null || element.prop("lang");
            plugin.call(
                element,
                explicitLanguage ? options : { ...options, language },
                ...args,
            );
        });
    }
    return Object.assign(localizedSelect, plugin);
}

if ($.fn.select2 === $.fn.selectWoo) {
    $.fn.select2 = $.fn.selectWoo = localizeSelect($.fn.selectWoo);
} else {
    $.fn.select2 = localizeSelect($.fn.select2);
    $.fn.selectWoo = localizeSelect($.fn.selectWoo);
}
