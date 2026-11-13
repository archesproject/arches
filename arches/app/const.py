from enum import Enum, unique
from uuid import UUID

from django.utils.translation import gettext as _, gettext_noop as _noop

IntegrityCheckDescriptions = {
    1005: _noop("Nodes with ontologies found in graphs without ontologies"),
    1012: _noop("Node Groups without contained nodes"),
    1013: _noop("Node Groups without a grouping node"),
    1014: _noop("Publication missing for language"),
    1015: _noop("Graphs missing slugs"),
    1016: _noop("Nodes with excess widgets"),
    1017: _noop("Nodes missing widgets"),
    1018: _noop("Cards with null or duplicate sortorders"),
    1020: _noop("Nodes with invalid default values"),
    1021: _noop("Card widgets with null or duplicate sortorders"),
}


@unique
class IntegrityCheck(Enum):
    NODE_HAS_ONTOLOGY_GRAPH_DOES_NOT = 1005
    NODELESS_NODE_GROUP = 1012
    NODEGROUP_WITHOUT_GROUPING_NODE = 1013
    PUBLICATION_MISSING_FOR_LANGUAGE = 1014
    GRAPH_MISSING_SLUG = 1015
    TOO_MANY_WIDGETS = 1016
    NO_WIDGETS = 1017
    NULL_OR_DUPLICATE_CARD_SORTORDER = 1018
    INVALID_DEFAULT_VALUE = 1020
    NULL_OR_DUPLICATE_WIDGET_SORTORDER = 1021

    def __str__(self):
        return _(IntegrityCheckDescriptions[self.value])


class ExtensionType(Enum):
    DATATYPES = "datatypes"
    ETL_MODULES = "etl_modules"
    FUNCTIONS = "functions"
    SEARCH_COMPONENTS = "search_components"
    PERMISSIONS_FRAMEWORKS = "permissions"


@unique
class DefaultLifecycleStates(Enum):
    PERPETUAL = UUID("4e2a6b8e-2489-4377-9c9f-29cfbd3e76c8")
    STANDARD = UUID("7e3cce56-fbfb-4a4b-8e83-59b9f9e7cb75")
    DRAFT = UUID("9375c9a7-dad2-4f14-a5c1-d7e329fdde4f")
    ACTIVE = UUID("f75bb034-36e3-4ab4-8167-f520cf0b4c58")
    RETIRED = UUID("d95d9c0e-0e2c-4450-93a3-d788b91abcc8")
