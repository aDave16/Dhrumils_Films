from io import BytesIO
import tempfile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import update_last_login
from django.contrib.auth.signals import user_logged_in
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import GalleryCategory, GalleryImage, GalleryProject


@override_settings(SESSION_ENGINE='django.contrib.sessions.backends.signed_cookies')
class StoryGalleryTests(TestCase):
    def setUp(self):
        media_dir = tempfile.TemporaryDirectory()
        self.addCleanup(media_dir.cleanup)
        media_settings = override_settings(MEDIA_ROOT=media_dir.name)
        media_settings.enable()
        self.addCleanup(media_settings.disable)
        self.category = GalleryCategory.objects.create(name='Weddings')

    def make_image(self, name):
        image_data = BytesIO()
        Image.new('RGB', (2, 2), color='gold').save(image_data, format='PNG')
        return SimpleUploadedFile(name, image_data.getvalue(), content_type='image/png')

    def test_admin_can_upload_cover_and_multiple_story_images(self):
        editor = get_user_model().objects.create_user(
            username='editor',
            password='test-password',
        )
        user_logged_in.disconnect(dispatch_uid='update_last_login')
        self.addCleanup(
            user_logged_in.connect,
            update_last_login,
            dispatch_uid='update_last_login',
        )
        self.client.force_login(editor)
        dashboard_response = self.client.get(reverse('admin_gallery'))
        self.assertContains(dashboard_response, 'name="category"')
        self.assertContains(dashboard_response, 'name="cover_image"')
        self.assertContains(dashboard_response, 'name="images"')
        self.assertContains(dashboard_response, 'color-scheme: dark;')

        response = self.client.post(
            reverse('dashboard_bulk_upload'),
            {
                'category': self.category.pk,
                'display_order': 0,
                'cover_image': self.make_image('cover.png'),
                'images': [
                    self.make_image('first.png'),
                    self.make_image('second.png'),
                ],
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        project = GalleryProject.objects.get(title='Weddings - cover')
        self.assertEqual(project.slug, 'weddings-cover')
        self.assertEqual(project.images.count(), 2)

    def test_stories_page_shows_cover_and_only_its_associated_images(self):
        project = GalleryProject.objects.create(
            title='Wedding Day',
            category=self.category,
            cover_image=self.make_image('cover.png'),
        )
        story_image = GalleryImage.objects.create(
            title='First dance',
            category=self.category,
            project=project,
            image=self.make_image('first-dance.png'),
        )
        unrelated_image = GalleryImage.objects.create(
            title='Unassigned photo',
            category=self.category,
            image=self.make_image('unassigned.png'),
        )

        response = self.client.get(reverse('portfolio'))

        self.assertContains(response, project.cover_image.url)
        self.assertContains(response, story_image.image.url)
        self.assertContains(response, '.story-gallery-dialog:not([open])')
        self.assertContains(response, 'class="story-gallery-dialog')
        self.assertNotContains(response, 'class="story-gallery ')
        self.assertNotContains(response, '<h2 class="text-xl font-light tracking-wide">')
        self.assertContains(response, 'data-story-gallery-close')
        self.assertContains(response, 'portfolio-image aspect-[4/7] w-full')
        self.assertContains(response, 'object-cover')
        self.assertEqual(response.content.count(b'class="portfolio-image'), 2)
        self.assertNotContains(response, unrelated_image.image.url)
        self.assertEqual(list(response.context['projects']), [project])

    def test_story_gallery_renders_all_images_in_the_grid(self):
        project = GalleryProject.objects.create(
            title='Wedding Day',
            category=self.category,
            cover_image=self.make_image('cover.png'),
        )
        images = [
            GalleryImage.objects.create(
                title=f'Photo {index}',
                category=self.category,
                project=project,
                image=self.make_image(f'photo-{index}.png'),
            )
            for index in range(5)
        ]

        response = self.client.get(reverse('portfolio'))

        for image in images:
            self.assertContains(response, image.image.url)
        self.assertEqual(
            response.content.count(b'class="portfolio-image'),
            len(images) + 1,
        )
