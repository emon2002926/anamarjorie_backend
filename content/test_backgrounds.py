from io import StringIO

from django.core.management import call_command

from common.testing import MediaTestCase, png

from .models import Region, RegionPhoto


class CheckBackgroundsTests(MediaTestCase):
    def test_lists_missing_repeated_and_lost_images(self):
        region = Region.objects.create(name='Europe')
        for day, color in ((1, (1, 1, 1)), (2, (1, 1, 1)), (3, (9, 9, 9)), (4, (5, 5, 5))):
            RegionPhoto.objects.create(region=region, position=day, image=png(f'{day}.png', color))
        lost = RegionPhoto.objects.get(position=4)
        lost.image.storage.delete(lost.image.name)
        out = StringIO()
        call_command('check_backgrounds', stdout=out)
        english, spanish = out.getvalue().split('Europe / ')[1:]
        self.assertIn('same image:  1, 2\n', english)
        self.assertIn('file lost:   4\n', english)
        self.assertIn('no image:    5, 6,', english)
        self.assertIn('no image:    1, 2, 3,', spanish)
        self.assertEqual(RegionPhoto.objects.count(), 4)
