import $ from "jquery";
import ko from "knockout";
import koMapping from "knockout-mapping";
import arches from "arches";
import WidgetViewModel from "viewmodels/widget";

export default function (params) {
    const NAME_LOOKUP = {};
    var self = this;

    params.configKeys = ["placeholder", "defaultValue", "showBrowseList"];
    this.multiple = !!ko.unwrap(params.node.config.multiValue);
    this.displayName = ko.observable("");
    this.selectionValue = ko.observable([]); // formatted version of this.value that select2 can use
    this.activeLanguage = arches.activeLanguage;

    WidgetViewModel.apply(this, [params]);

    // "Browse List" button in the Vue widget. A missing setting means shown.
    this.isBrowseListShown = ko.pureComputed(
        () => self.showBrowseList() !== false,
    );
    this.toggleShowBrowseList = function () {
        self.showBrowseList(!self.isBrowseListShown());
        // WidgetViewModel only marks the widget as changed for truthy values,
        // so turning the setting off has to do it here.
        if (ko.isObservable(params.graphDesignerHasDirtyWidget)) {
            params.graphDesignerHasDirtyWidget(true);
        }
    };

    this.getPrefLabel = function (labels) {
        return (
            koMapping
                .toJS(labels)
                ?.find(
                    (label) =>
                        label.language_id === arches.activeLanguage &&
                        label.valuetype_id === "prefLabel",
                )?.value || arches.translations.unlabeledItem
        );
    };

    this.isLabel = function (value) {
        return ["prefLabel", "altLabel"].includes(value.valuetype_id);
    };

    this.displayValue = ko.computed(function () {
        const val = self.value();
        let name = null;
        if (val) {
            if (typeof val === "string") {
                // This is only when using the "like" function of advanced search
                name = val;
            } else {
                name = val
                    .map((item) => self.getPrefLabel(item.labels))
                    .join(", ");
            }
        }
        return name;
    });

    this.valueAndSelectionDiffer = function (value, selection) {
        if (!(ko.unwrap(value) instanceof Array)) {
            return true;
        }
        const valueIds = ko.unwrap(value).map((val) => {
            const listItemLabels = ko.unwrap(val.labels);
            return ko.unwrap(listItemLabels[0]?.list_item_id);
        });
        return JSON.stringify(selection) !== JSON.stringify(valueIds);
    };

    this.selectionValue.subscribe((selection) => {
        if (selection) {
            if (!(selection instanceof Array)) {
                selection = [selection];
            }
            if (self.valueAndSelectionDiffer(self.value, selection)) {
                const newItem = selection.map((id) => {
                    return {
                        labels: NAME_LOOKUP[id].labels,
                        list_id: NAME_LOOKUP[id]["list_id"],
                        uri: NAME_LOOKUP[id]["uri"],
                    };
                });
                self.value(newItem);
            }
        } else {
            self.value(null);
        }
    });

    this.value.subscribe((val) => {
        if (val?.length) {
            self.selectionValue(
                val.map((item) => {
                    const listItemLabels = ko.unwrap(item.labels);
                    return ko.unwrap(listItemLabels[0]?.list_item_id);
                }),
            );
        } else {
            self.selectionValue(null);
        }
    });

    this.select2Config = {
        value: self.selectionValue,
        minimumInputLength: 0,
        clickBubble: true,
        disabled: self.disabled,
        multiple: this.multiple,
        closeOnSelect: true,
        placeholder: self.placeholder,
        allowClear: true,
        ajax: {
            url: arches.urls.controlled_list_filtered(
                ko.unwrap(params.node.config.controlledList),
            ),
            dataType: "json",
            quietMillis: 250,
            data: function (requestParams) {
                return {
                    term: requestParams.term || "",
                    flat: true,
                };
            },
            processResults: function (data, requestParams) {
                const items = data.items;
                const term = (requestParams?.term || "").toLowerCase();
                items.forEach((item) => {
                    item["list_id"] = item.list_id;
                    item.uri = item.uri;
                    item.disabled = item.guide;
                    item.labels = item.values.filter((val) =>
                        self.isLabel(val),
                    );
                    if (term) {
                        item._filtered = true;
                    }
                });
                return {
                    results: items,
                    pagination: { more: false },
                };
            },
        },
        templateResult: function (item) {
            if (item.uri) {
                const text =
                    self.getPrefLabel(item.labels) ||
                    arches.translations.searching + "...";
                NAME_LOOKUP[item.labels[0].list_item_id] = {
                    prefLabel: text,
                    labels: item.labels,
                    list_id: item.list_id,
                    uri: item.uri,
                };
                if (item._filtered && item.parent_path) {
                    return (
                        text +
                        '<span style="display:block;font-size:0.85em;opacity:0.6;">(' +
                        item.parent_path +
                        ")</span>"
                    );
                }
                let indentation = "";
                for (let i = 0; i < item.depth; i++) {
                    indentation += "&nbsp;&nbsp;&nbsp;&nbsp;";
                }
                return indentation + text;
            }
        },
        templateSelection: function (item) {
            if (!item.uri) {
                // option has a different shape when coming from initSelection vs templateResult
                return item.text;
            } else {
                return NAME_LOOKUP[item.labels[0].list_item_id]["prefLabel"];
            }
        },
        escapeMarkup: function (markup) {
            return markup;
        },
        initComplete: false,
        initSelection: function (el, callback) {
            const setSelectionData = function (data) {
                const valueData = koMapping.toJS(self.value());

                valueData.forEach(function (value) {
                    NAME_LOOKUP[value.labels[0].list_item_id] = {
                        prefLabel: self.getPrefLabel(value.labels),
                        labels: value.labels,
                        list_id: value.list_id,
                        uri: value.uri,
                    };
                });

                if (!self.select2Config.initComplete) {
                    valueData.forEach(function (data) {
                        const option = new Option(
                            self.getPrefLabel(data.labels),
                            data.labels[0].list_item_id,
                            true,
                            true,
                        );
                        $(el).append(option);
                        self.selectionValue().push(data.labels[0].list_item_id);
                    });
                    self.select2Config.initComplete = true;
                }
                callback(valueData);
            };

            if (self.value()?.length) {
                setSelectionData();
            } else {
                callback([]);
            }
        },
    };
    this.select2ConfigMulti = { ...this.select2Config };
    this.select2ConfigMulti.multiple = true;
}
