"""Generate on writes only. Never transcode a month of photos in a GET."""
import shutil

from django.db import transaction
from django.db.models.signals import post_save, pre_delete, pre_save

from accounts.models import Child, User
from common.images import directory, generate_safely
from diary.models import EntryMedia, UserBackground
from .models import DailyQuote, InspirationPhoto, Region, RegionPhoto

IMAGES = {
    User: ('avatar', 'avatar'),
    Child: ('photo', 'child'),
    Region: ('cover_image', 'region'),
    RegionPhoto: ('image', 'background'),
    InspirationPhoto: ('image', 'background'),
    DailyQuote: ('image', 'banner'),
    UserBackground: ('image', 'background'),
    EntryMedia: ('file', 'photo'),
}


def remember(sender, instance, raw, update_fields, **kwargs):
    attr, _ = IMAGES[sender]
    if raw or (update_fields is not None and attr not in update_fields):
        return
    if sender is EntryMedia and instance.kind != EntryMedia.Kind.PHOTO:
        return
    file = getattr(instance, attr)
    old = None
    if not instance._state.adding:
        old = sender.objects.filter(pk=instance.pk).values_list(attr, flat=True).first()
    if old != file.name or not file._committed:
        instance._changed_image = old


def publish(sender, instance, **kwargs):
    if not hasattr(instance, '_changed_image'):
        return
    old = instance._changed_image
    del instance._changed_image
    attr, kind = IMAGES[sender]
    file = getattr(instance, attr)

    def update():
        if old:
            shutil.rmtree(directory(old), ignore_errors=True)
        if file:
            generate_safely(file, kind)
    transaction.on_commit(update)


def remove(sender, instance, **kwargs):
    attr, _ = IMAGES[sender]
    file = getattr(instance, attr)
    # API delete handlers may have already cleared the FieldFile on this instance.
    name = file.name or sender.objects.filter(pk=instance.pk).values_list(attr, flat=True).first()
    if name:
        folder = directory(name)
        def cleanup():
            shutil.rmtree(folder, ignore_errors=True)
            if sender in (User, Child, EntryMedia, UserBackground):
                file.storage.delete(name)
        transaction.on_commit(cleanup)


for model in IMAGES:
    pre_save.connect(remember, sender=model)
    post_save.connect(publish, sender=model)
    pre_delete.connect(remove, sender=model)
