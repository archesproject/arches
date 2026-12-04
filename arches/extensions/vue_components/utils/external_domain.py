import logging

from arches.app.const import ExtensionType
from arches.app.datatypes.abstract.external_domain import BaseExternalDomainDataType
from arches.app.datatypes.datatypes import DataTypeFactory
from arches.app.models import models
from arches.app.utils.module_importer import get_class_from_modulename

EXTERNAL_DOMAIN_SELECT_WIDGET_COMPONENT = "arches_vue_components/widgets/ExternalDomainSelectWidget/ExternalDomainSelectWidget.vue"

logger = logging.getLogger(__name__)


def is_external_domain_datatype(datatype_name):
    if not datatype_name:
        return False
    d_datatype = (
        DataTypeFactory().datatypes.get(datatype_name)
        or models.DDataType.objects.filter(datatype=datatype_name).first()
    )
    if d_datatype is None:
        return False
    try:
        datatype_class = get_class_from_modulename(
            d_datatype.modulename, d_datatype.classname, ExtensionType.DATATYPES
        )
    except Exception:
        logger.warning("Could not load datatype %s", datatype_name, exc_info=True)
        return False
    return issubclass(datatype_class, BaseExternalDomainDataType)


def external_domain_datatype_names():
    factory = DataTypeFactory()
    return [name for name in factory.datatypes if is_external_domain_datatype(name)]
