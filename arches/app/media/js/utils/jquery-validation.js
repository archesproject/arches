import $ from "jquery";
import arches from "arches";
import "jquery-validate";

$.extend($.validator.messages, arches.translations.validationMessages);
