import ko from 'knockout';
import arches from 'arches';
import dateDatatypeTemplate from 'templates/views/components/datatypes/date.htm';
import 'bindings/datepicker';
import 'bindings/select2-query';


var name = 'date-datatype-config';
const viewModel = function(params) {
    var self = this;
        
    this.search = params.search;
    if (!this.search) {
        this.dateFormat = params.config.dateFormat;
        this.dateFormatOptions = ko.observableArray([{
            'id': 'YYYY-MM-DD HH:mm:ssZ',
            'text': arches.translations.isoTimeFormat
        }, {
            'id': 'YYYY-MM-DD',
            'text': arches.translations.isoDateFormat
        }, {
            'id': 'YYYY-MM',
            'text': arches.translations.isoMonthFormat
        }, {
            'id': 'YYYY',
            'text': arches.translations.ceYearFormat
        }]);

        this.onDateFormatSelection = function(val, e) {
            this.dateFormat(e.currentTarget.value);
        };
    }

    if (this.search) {
        var config = params.node.config || params.datatype.defaultconfig;
        var filter = params.filterValue();
        this.dateFormat = config.dateFormat;
        this.node = params.node;
        this.op = ko.observable(filter.op || 'eq');
        this.searchValue = ko.observable(filter.val || '');
        this.filterValue = ko.computed(function() {
            return {
                op: self.op(),
                val: self.searchValue()
            };
        }).extend({ throttle: 750 });
        params.filterValue(this.filterValue());
        this.filterValue.subscribe(function(val) {
            params.filterValue(val);
        });
    }
};

ko.components.register(name, {
    viewModel: viewModel,
    template: dateDatatypeTemplate,
});

export default name;
