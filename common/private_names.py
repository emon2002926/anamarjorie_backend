"""Files of a user open without signing in, so nobody may be able to guess the address.

Phones name photos "scaled_1000000022.png": the next number is the next photo.
"""

import os
import secrets
import shutil
from pathlib import Path

from django.db import transaction

from .images import directory


def private_name(folder, filename):
    """A name in [folder] that cannot be guessed, with the ending of [filename]."""
    ending = Path(filename).suffix.lower()[:10]
    return f'{folder}/{secrets.token_urlsafe(16)}{ending}'


def rename_all(model, attr):
    """Gives every file that [model] keeps in [attr] such a name. For migrations: the old
    files go only when the new names are saved, so nothing is lost if it fails."""
    moved = []
    for row in model.objects.exclude(**{attr: ''}).only(attr).order_by('pk'):
        field = getattr(row, attr)
        old = Path(field.path)
        if not old.is_file():
            continue
        name = private_name(Path(field.name).parent.as_posix(), field.name)
        new = Path(field.storage.path(name))
        try:
            os.link(old, new)  # the same file under a second name: no extra space
        except OSError:
            shutil.copy2(old, new)
        model.objects.filter(pk=row.pk).update(**{attr: name})
        moved.append((old, directory(field.name), directory(name)))

    def finish():
        for old, copies, new_copies in moved:
            old.unlink(missing_ok=True)
            if copies.is_dir():  # the small copies are still good
                new_copies.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(copies, new_copies)

    transaction.on_commit(finish)
