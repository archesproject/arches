import ko from "knockout";
import arches from "arches";
import WidgetViewModel from "viewmodels/widget";
import controlledListUtils from "utils/controlled-list";

const optionsByUrl = {};

function fetchOptions(url) {
    if (!optionsByUrl[url]) {
        optionsByUrl[url] = window.fetch(url).then(function (response) {
            if (!response.ok) {
                throw new Error(response.statusText);
            }
            return response.json();
        });
    }
    return optionsByUrl[url];
}

function flattenOptions(options, depth) {
    return options.flatMap(function (option) {
        return [{ ...option, depth: depth }].concat(
            flattenOptions(option.children, depth + 1),
        );
    });
}

export default function (params) {
    const self = this;

    params.configKeys = ["labelValueType"];

    WidgetViewModel.apply(this, [params]);

    this.multiple = ko.unwrap(params.node.config.multiValue) === true;
    this.items = ko.observableArray();
    this.isLoading = ko.observable(true);

    function getReferences() {
        return ko.toJS(self.value()) ?? [];
    }

    function getListItemId(reference) {
        return reference.labels[0].list_item_id;
    }

    function getOptionsUrl(includeNotes) {
        const parameters = new URLSearchParams({
            graph_slug: params.node.graph.attributes.slug,
            node_alias: ko.unwrap(params.node.alias),
        });
        if (includeNotes) {
            parameters.set("include_notes", "true");
        }
        return `${arches.urls.controlled_list_options}?${parameters}`;
    }

    this.getItemLabel = function (item) {
        const labelValueType = ko.unwrap(self.labelValueType);
        if (item.guide || !labelValueType) {
            return item.display_value;
        }
        const note = (item.note_values ?? []).find(function (value) {
            return (
                value.valuetype_id === labelValueType &&
                value.language_id === arches.activeLanguage
            );
        });
        return note ? note.value : item.display_value;
    };

    this.isItemSelected = function (item) {
        return getReferences().some(function (reference) {
            return getListItemId(reference) === item.list_item_id;
        });
    };

    this.toggleItemSelection = function (item) {
        if (self.disabled()) {
            return;
        }
        const references = getReferences();
        const remainingReferences = references.filter(function (reference) {
            return getListItemId(reference) !== item.list_item_id;
        });
        const reference = {
            list_id: ko.unwrap(params.node.config.controlledList),
            uri: item.uri,
            labels: item.list_item_values,
        };
        if (remainingReferences.length < references.length) {
            self.value(
                remainingReferences.length > 0 ? remainingReferences : null,
            );
        } else if (self.multiple) {
            self.value(references.concat([reference]));
        } else {
            self.value([reference]);
        }
    };

    this.displayValue = ko.computed(function () {
        return getReferences()
            .map(function (reference) {
                return controlledListUtils.getPrefLabel({
                    values: reference.labels,
                });
            })
            .join(", ");
    });

    this.disposables.push(
        ko.computed(function () {
            const includeNotes = Boolean(ko.unwrap(self.labelValueType));
            fetchOptions(getOptionsUrl(includeNotes))
                .then(function (options) {
                    self.items(flattenOptions(options, 0));
                })
                .finally(function () {
                    self.isLoading(false);
                });
        }),
    );
}
