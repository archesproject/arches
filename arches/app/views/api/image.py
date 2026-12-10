import os
import uuid

import filetype
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.files.base import ContentFile
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_exempt

from arches.app.models import models
from arches.app.models.system_settings import settings
from arches.app.models.tile import Tile as TileProxyModel
from arches.app.utils.file_validator import FileValidator
from arches.app.utils.permission_backend import user_can_edit_resource
from arches.app.utils.response import JSONErrorResponse, JSONResponse
from arches.app.views.api import APIBase

IMAGE_EXTENSION_ALIASES = {"jpeg": "jpg", "tiff": "tif"}


@method_decorator(csrf_exempt, name="dispatch")
class Images(APIBase):
    # meant to handle uploading of full sized images from a mobile client
    def post(self, request):
        if request.user.is_anonymous or request.user.username == "anonymous":
            return JSONErrorResponse(_("Authentication required"), status=401)

        tileid = request.POST.get("tileid")
        fileid = request.POST.get("file_id")
        nodeid = request.POST.get("nodeid")
        file_name = os.path.basename(request.POST.get("file_name", "temp.jpg"))
        file_data = request.FILES.get("data")
        if not (tileid and fileid and nodeid and file_name and file_data):
            return JSONErrorResponse(_("Missing required parameters"), status=400)

        try:
            fileid = str(uuid.UUID(fileid))
            tile = TileProxyModel.objects.get(pk=tileid)
        except (ValueError, ValidationError):
            return JSONErrorResponse(_("Invalid parameters"), status=400)
        except ObjectDoesNotExist:
            return JSONErrorResponse(_("Tile not found"), status=404)

        if not (
            user_can_edit_resource(request.user, str(tile.resourceinstance_id))
            and request.user.has_perm("write_nodegroup", tile.nodegroup)
        ):
            return JSONErrorResponse(_("Permission denied"), status=403)

        images = [
            image
            for image in (tile.get_tile_data(request.user.pk).get(nodeid) or [])
            if isinstance(image, dict) and image.get("file_id") == fileid
        ]
        existing = models.File.objects.filter(pk=fileid).first()
        if not images or (existing and existing.tile_id != tile.pk):
            return JSONErrorResponse(_("File is not part of this tile"), status=400)

        extension = os.path.splitext(file_name)[1].lstrip(".").lower()
        contents = file_data.read()
        file_data.seek(0)
        detected = filetype.guess(contents)
        if extension not in settings.FILE_TYPES or (
            detected
            and IMAGE_EXTENSION_ALIASES.get(detected.extension, detected.extension)
            != IMAGE_EXTENSION_ALIASES.get(extension, extension)
        ):
            return JSONErrorResponse(_("Invalid file type"), status=400)
        errors = FileValidator().validate_file_type(file_data, extension=extension)
        file_data.seek(0)
        if errors:
            return JSONErrorResponse(_("Invalid file type"), status=400)

        image_file = existing or models.File(pk=fileid)
        image_file.tile = tile
        image_file.path.save(file_name, ContentFile(contents))
        for image in images:
            image["url"] = image_file.path.url
            image["size"] = image_file.path.size
        # skip TileProxyModel.save() side effects; call the base model save
        super(TileProxyModel, tile).save()
        tile.index()

        return JSONResponse()
