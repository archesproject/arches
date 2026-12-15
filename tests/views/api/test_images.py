"""
ARCHES - a program developed to inventory and manage immovable cultural heritage.
Copyright (C) 2013 J. Paul Getty Trust and World Monuments Fund

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as
published by the Free Software Foundation, either version 3 of the
License, or (at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program. If not, see <http://www.gnu.org/licenses/>.
"""

import uuid

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from guardian.shortcuts import assign_perm

from arches.app.models import models
from arches.app.models.resource import Resource
from tests.base_test import ArchesTestCase


class ImagesAPITests(ArchesTestCase):
    graph_fixtures = ["All_Datatypes"]
    graph_id = "d71a8f56-987f-4fd1-87b5-538378740f15"
    nodegroup_id = node_id = "1d1bfbea-c8bf-11ed-bf64-0242ac130009"
    file_id = "64d698ae-9c5f-433c-967a-f037261dc369"
    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff"
        b"\xff?\x00\x05\xfe\x02\xfe\xa7\x9d\x81\x81\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.add_users()
        resource = Resource.objects.create(graph_id=cls.graph_id)
        cls.tile = models.TileModel.objects.create(
            nodegroup_id=cls.nodegroup_id,
            resourceinstance=resource,
            data={
                cls.node_id: [
                    {"file_id": cls.file_id, "name": "a.png", "url": "", "size": 0}
                ]
            },
        )
        cls.url = reverse("images")

    def tearDown(self):
        for image_file in models.File.objects.all():
            image_file.path.delete(save=False)

    def upload(self, username=None, **overrides):
        if username:
            self.client.login(username=username, password="Test12345!")
        else:
            self.client.logout()
        payload = {
            "tileid": str(self.tile.pk),
            "nodeid": self.node_id,
            "file_id": self.file_id,
            "file_name": "a.png",
            "data": SimpleUploadedFile("a.png", self.png, content_type="image/png"),
        }
        payload.update(overrides)
        return self.client.post(self.url, payload)

    def test_anonymous_rejected(self):
        self.assertEqual(self.upload().status_code, 401)
        self.assertFalse(models.File.objects.filter(pk=self.file_id).exists())

    def test_user_without_edit_permission_rejected(self):
        User.objects.create_user(username="nobody", password="Test12345!")
        self.assertEqual(self.upload("nobody").status_code, 403)
        self.assertFalse(models.File.objects.filter(pk=self.file_id).exists())

    def test_file_not_in_tile_rejected_and_existing_file_untouched(self):
        other_id = str(uuid.uuid4())
        existing = models.File.objects.create(fileid=other_id)
        existing.path.save("orig.png", ContentFile(b"original"))
        original_path = existing.path.name
        response = self.upload("ben", file_id=other_id)
        self.assertEqual(response.status_code, 400)
        existing.refresh_from_db()
        self.assertEqual(existing.path.name, original_path)
        self.assertEqual(existing.path.read(), b"original")

    def test_disallowed_file_type_rejected(self):
        response = self.upload(
            "ben",
            file_name="a.exe",
            data=SimpleUploadedFile("a.exe", b"MZ\x90\x00\x03"),
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(models.File.objects.filter(pk=self.file_id).exists())

    def test_editor_can_upload(self):
        self.assertEqual(self.upload("ben").status_code, 200)
        image_file = models.File.objects.get(pk=self.file_id)
        self.assertEqual(image_file.tile_id, self.tile.pk)
        self.tile.refresh_from_db()
        entry = self.tile.data[self.node_id][0]
        self.assertEqual(entry["url"], image_file.path.url)
        self.assertEqual(entry["size"], len(self.png))

    def test_editor_can_upload_to_provisional_entry(self):
        ben = User.objects.get(username="ben")
        provisional = {"file_id": self.file_id, "name": "a.png", "url": "", "size": 0}
        tile = models.TileModel.objects.get(pk=self.tile.pk)
        original_data = tile.data
        tile.data = {self.node_id: []}
        tile.provisionaledits = {
            str(ben.pk): {
                "value": {self.node_id: [provisional]},
                "action": "create",
                "status": "review",
            }
        }
        tile.save()
        self.assertEqual(self.upload("ben").status_code, 200)
        tile.refresh_from_db()
        entry = tile.provisionaledits[str(ben.pk)]["value"][self.node_id][0]
        self.assertEqual(entry["size"], len(self.png))
        self.assertTrue(entry["url"])
        self.assertEqual(tile.data, {self.node_id: []})
        self.assertNotEqual(tile.data, original_data)

    def test_extension_must_be_allowed_and_match_content(self):
        for name in ("a.html", "a.jpg"):
            response = self.upload("ben", file_name=name)
            self.assertEqual(response.status_code, 400, name)
            self.assertFalse(models.File.objects.filter(pk=self.file_id).exists())
        with override_settings(FILE_TYPE_CHECKING=None):
            self.assertEqual(self.upload("ben", file_name="a.html").status_code, 400)
        self.assertEqual(self.upload("ben", file_name="a.PNG").status_code, 200)

    def test_second_upload_requires_reviewer(self):
        self.assertEqual(self.upload("ben").status_code, 200)
        image_file = models.File.objects.get(pk=self.file_id)
        name = image_file.path.name
        changed = self.png + b"\x00"
        response = self.upload(
            "ben", data=SimpleUploadedFile("a.png", changed, content_type="image/png")
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(image_file.path.storage.open(name).read(), self.png)

        response = self.upload(
            "sam", data=SimpleUploadedFile("a.png", changed, content_type="image/png")
        )
        self.assertEqual(response.status_code, 200)
        image_file.refresh_from_db()
        self.assertEqual(
            image_file.path.storage.open(image_file.path.name).read(), changed
        )
        if image_file.path.name != name:
            self.assertFalse(image_file.path.storage.exists(name))

    def test_file_owned_by_another_tile_rejected(self):
        other_tile = models.TileModel.objects.create(
            nodegroup_id=self.nodegroup_id,
            resourceinstance=Resource.objects.create(graph_id=self.graph_id),
            data={},
        )
        existing = models.File.objects.create(fileid=self.file_id, tile=other_tile)
        existing.path.save("orig.png", ContentFile(b"original"))
        self.assertEqual(self.upload("ben").status_code, 400)
        existing.refresh_from_db()
        self.assertEqual(existing.tile_id, other_tile.pk)
        self.assertEqual(existing.path.read(), b"original")

    def test_non_image_content_rejected(self):
        for name, data in (("a.png", b"<html></html>"), ("a.pdf", b"%PDF-1.4\n%%EOF")):
            response = self.upload(
                "ben", file_name=name, data=SimpleUploadedFile(name, data)
            )
            self.assertEqual(response.status_code, 400, name)
            self.assertFalse(models.File.objects.filter(pk=self.file_id).exists())

    def test_invalid_requests_rejected(self):
        self.assertEqual(self.upload("ben", tileid="").status_code, 400)
        self.assertEqual(self.upload("ben", file_id="nope").status_code, 400)
        self.assertEqual(self.upload("ben", tileid=str(uuid.uuid4())).status_code, 404)

    def test_user_without_nodegroup_write_rejected(self):
        nodegroup = models.NodeGroup.objects.get(pk=self.nodegroup_id)
        assign_perm(
            "no_access_to_nodegroup", User.objects.get(username="ben"), nodegroup
        )
        self.assertEqual(self.upload("ben").status_code, 403)
        self.assertFalse(models.File.objects.filter(pk=self.file_id).exists())
