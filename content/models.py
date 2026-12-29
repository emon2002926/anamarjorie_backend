from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.text import slugify


class Region(models.Model):
    """A continent the user picks; drives which daily background photos they see."""

    name = models.CharField(max_length=60, unique=True)
    name_es = models.CharField('name (Spanish)', max_length=60, blank=True)
    slug = models.SlugField(max_length=60, unique=True, blank=True)
    cover_image = models.ImageField(upload_to='regions/covers/', blank=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


LANGUAGES = [('en', 'English'), ('es', 'Español')]
DEFAULT_LANGUAGE = 'en'


def _share():
    return models.FloatField(default=0.5, validators=[MinValueValidator(0), MaxValueValidator(1)])


class DayPhoto(models.Model):
    """A photo that fills the screen on day N of every month. It keeps its shape, so a
    phone shows only a part of it: the admin chooses which."""

    # 0 is the left or upper edge of the photo, 1 the other one.
    focus_x = _share()
    focus_y = _share()

    class Meta:
        abstract = True


class RegionPhoto(DayPhoto):
    """One of the ~30 daily backgrounds of a region, per app language. Day N of
    every month shows the photo at position N (wrapping if there are fewer photos
    than days). A day with no photo in a language shows that day's English one."""

    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name='photos')
    language = models.CharField(max_length=5, choices=LANGUAGES, default=DEFAULT_LANGUAGE)
    position = models.PositiveIntegerField(help_text='1 = first day of the month')
    image = models.ImageField(upload_to='regions/photos/')

    class Meta:
        ordering = ['region', 'language', 'position', 'id']
        unique_together = [('region', 'language', 'position')]

    def __str__(self):
        return f'{self.region} · {self.language} · day {self.position}'


class InspirationPhoto(DayPhoto):
    """The background of the Daily Inspiration page of day N of every month. It is only
    for that day: a day without one shows its RegionPhoto."""

    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name='inspiration_photos')
    language = models.CharField(max_length=5, choices=LANGUAGES, default=DEFAULT_LANGUAGE)
    position = models.PositiveIntegerField(help_text='1 = first day of the month')
    image = models.ImageField(upload_to='regions/inspirations/')

    class Meta:
        ordering = ['region', 'language', 'position', 'id']
        unique_together = [('region', 'language', 'position')]

    def __str__(self):
        return f'{self.region} · {self.language} · inspiration day {self.position}'


class DailyQuote(models.Model):
    """The home-banner content of one day: the sentence and an optional banner image.
    Day N of every month shows quote N; without a banner image the day's background is used."""

    language = models.CharField(max_length=5, choices=LANGUAGES, default=DEFAULT_LANGUAGE)
    position = models.PositiveIntegerField(help_text='1 = first day of the month')
    text = models.TextField(blank=True)
    image = models.ImageField(upload_to='banners/', blank=True, help_text='Optional banner image for the home screen.')

    class Meta:
        ordering = ['position']
        unique_together = [('language', 'position')]

    def __str__(self):
        return f'{self.language} {self.position}. {self.text[:50]}'


class Page(models.Model):
    class Slug(models.TextChoices):
        ABOUT = 'about', 'About Us'
        TERMS = 'terms', 'Terms & Conditions'
        PRIVACY = 'privacy', 'Privacy Policy'

    slug = models.SlugField(choices=Slug.choices, unique=True)
    title = models.CharField(max_length=120)
    body = models.TextField(help_text='Separate sections with a blank line. A line starting with "# " is a section heading.')
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class Faq(models.Model):
    question = models.CharField(max_length=255)
    answer = models.TextField()
    # Empty: the app shows the English text.
    question_es = models.CharField('question (Spanish)', max_length=255, blank=True)
    answer_es = models.TextField('answer (Spanish)', blank=True)
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'FAQ'
        verbose_name_plural = 'FAQs'

    def __str__(self):
        return self.question
