from arches.app.datatypes.abstract.external_domain import BaseExternalDomainDataType
from arches.app.datatypes.datatypes import DataTypeFactory

EXTERNAL_DOMAIN_SELECT_WIDGET_COMPONENT = "arches_vue_components/widgets/ExternalDomainSelectWidget/ExternalDomainSelectWidget.vue"


def is_external_domain_datatype(datatype_name):
    if not datatype_name:
        return False
    try:
        datatype = DataTypeFactory().get_instance(datatype_name)
    except (KeyError, ImportError, AttributeError):
        return False
    return isinstance(datatype, BaseExternalDomainDataType)


def external_domain_datatype_names():
    factory = DataTypeFactory()
    return [name for name in factory.datatypes if is_external_domain_datatype(name)]
