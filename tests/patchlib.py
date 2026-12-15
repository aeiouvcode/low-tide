"""patchlib: the lane's patch mechanism, because four string replacements is a hope and not a patch.

WHY THIS EXISTS. The 12:00 sea build scaled the detail with four str.replace calls and one of them asked for a string
the shader does not contain - "(m0-nz)" where the shader says "(m0-mz)". The replacement silently did nothing, one
component of the detail stayed at full amplitude, and every number downstream described a build nobody had specified.
The endpoint decision was made on that build.

    import patchlib
    fa = patchlib.sub(fa, 'old text', 'new text')          # asserts exactly one match
    fa = patchlib.sub_all(fa, [('a', 'b'), ('c', 'd')])    # asserts every one of them

A no-match and a double-match are both errors here. If a patch is meant to leave something alone, it says so with
patchlib.keep(), which asserts the anchor is still present and untouched.
"""


def sub(text, old, new, note=''):
    n = text.count(old)
    if n != 1:
        raise AssertionError('patchlib: anchor matched %d times, expected 1%s: %r'
                             % (n, (' (' + note + ')') if note else '', old[:90]))
    if new == old:
        raise AssertionError('patchlib: the replacement is identical to the anchor%s, so this patch does nothing: %r'
                             % ((' (' + note + ')') if note else '', old[:90]))
    out = text.replace(old, new)
    if out == text:
        raise AssertionError('patchlib: text unchanged after replacing%s: %r'
                             % ((' (' + note + ')') if note else '', old[:90]))
    return out


def sub_all(text, pairs, note=''):
    for old, new in pairs:
        text = sub(text, old, new, note)
    return text


def keep(text, anchor, note=''):
    """assert that a string a patch deliberately does NOT touch is still there, exactly once."""
    n = text.count(anchor)
    if n != 1:
        raise AssertionError('patchlib: keep() anchor matched %d times, expected 1%s: %r'
                             % (n, (' (' + note + ')') if note else '', anchor[:90]))
    return text


def distinct(builds, note=''):
    """THE POSITIVE CONTROL. Assert every build's source hashes differently before anything is measured.

    Four builds that render identically produce a tidy table showing that a term does nothing, and that table is
    indistinguishable in shape from a real finding. A crash is caught in a second; a uniform result looks like evidence.
    Returns {name: short hash} so the hashes can be printed beside the numbers.
    """
    import hashlib
    hashes = {k: hashlib.md5(v.encode()).hexdigest()[:10] for k, v in builds.items()}
    seen = {}
    for k, h in hashes.items():
        if h in seen:
            raise AssertionError('patchlib: %r and %r are the same shader (%s)%s - a sweep of one build is not a sweep'
                                 % (seen[h], k, h, (' (' + note + ')') if note else ''))
        seen[h] = k
    return hashes
