"""What several runs work out in the same way from the same game files, kept in a file between them."""
import hashlib
import json
import os


def kept(path, sources, make):
    """make() -> what JSON can hold, or that of the last time from the file `path` (None: always make it).  sources: the converters
    it depends on; the file counts only as long as they are the same."""
    if not path:
        return make()
    key = hashlib.sha256()
    for s in sources:
        with open(s, 'rb') as f:
            key.update(f.read())
    key = key.hexdigest()
    try:
        with open(path, encoding='ascii') as f:
            old = json.load(f)
        if old['key'] == key:
            return old['value']
    except (OSError, ValueError, KeyError, TypeError):
        pass
    value, part = make(), '%s.%d' % (path, os.getpid())
    with open(part, 'w', encoding='ascii') as f:
        json.dump({'key': key, 'value': value}, f)
    os.replace(part, path)
    return value
