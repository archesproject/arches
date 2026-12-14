from django.core.management.commands.makemessages import (
    Command as DjangoMakeMessagesCommand,
)


class Command(DjangoMakeMessagesCommand):
    xgettext_options = [
        *DjangoMakeMessagesCommand.xgettext_options,
        "--keyword=_noop",
    ]
