import ko from "knockout";
import arches from "arches";
import WidgetViewModel from "viewmodels/widget";
import controlledListUtils from "utils/controlled-list";

const LABEL_TYPES = ["prefLabel", "altLabel"];

export default function (params) {
    const self = this;

    params.configKeys = ["labelValueType"];

    WidgetViewModel.apply(this, [params]);

    this.multiple = ko.unwrap(params.node.config.multiValue) === true;
    this.items = ko.observableArray();
    this.isLoading = ko.observable(true);
    this.getPrefLabel = controlledListUtils.getPrefLabel;

    function getReferences() {
        return ko.toJS(self.value()) ?? [];
    }

    function getListItemId(reference) {
        return reference.labels[0].list_item_id;
    }

    function buildReference(item) {
        return {
            list_id: item.list_id,
            uri: item.uri,
            labels: item.values.filter(function (value) {
                return LABEL_TYPES.includes(value.valuetype_id);
            }),
        };
    }

    this.getItemLabel = function (item) {
        const labelValueType = ko.unwrap(self.labelValueType);
        const note = item.values.find(function (value) {
            return (
                value.valuetype_id === labelValueType &&
                value.language_id === arches.activeLanguage
            );
        });
        if (note) {
            return note.value;
        }
        return controlledListUtils.getPrefLabel(item);
    };

    this.isItemSelected = function (item) {
        return getReferences().some(function (reference) {
            return getListItemId(reference) === item.id;
        });
    };

    this.toggleItemSelection = function (item) {
        if (self.disabled()) {
            return;
        }
        const references = getReferences();
        const remainingReferences = references.filter(function (reference) {
            return getListItemId(reference) !== item.id;
        });
        if (remainingReferences.length < references.length) {
            self.value(remainingReferences.length > 0 ? remainingReferences : null);
        } else if (self.multiple) {
            self.value(references.concat([buildReference(item)]));
        } else {
            self.value([buildReference(item)]);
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

    controlledListUtils
        .getListItems(params.node.config.controlledList)
        .then(function (items) {
            self.items(items);
        })
        .finally(function () {
            self.isLoading(false);
        });
}
