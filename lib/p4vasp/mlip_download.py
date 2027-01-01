"""Size and SHA-256 checked model downloads. Call in the manager worker."""
import hashlib
from urllib.request import urlopen


def verified_file(job, target, scratch, url, expected_size, sha256):
    cached = target.is_file()
    job.progress(('Verifying ' if cached else 'Downloading ') + target.name + '…')
    digest = hashlib.sha256()
    size = 0
    source = target.open('rb') if cached else urlopen(url, timeout=45)
    with source as stream, scratch.open('wb') as out:
        while chunk := stream.read(1024 * 1024):
            job.check_cancelled()
            size += len(chunk)
            if size > expected_size:
                break
            digest.update(chunk)
            if not cached:
                out.write(chunk)
    if size != expected_size or digest.hexdigest() != sha256:
        raise ValueError(f'{target.name} checksum mismatch. Check the download or move the existing file aside.')
    if not cached:
        scratch.replace(target)
    return target
