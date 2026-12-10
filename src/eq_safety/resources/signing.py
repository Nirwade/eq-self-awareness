"""Check a country pack's signature with the system's `ssh-keygen` (no extra library, nothing sent anywhere).

A person signs a pack with their own SSH key:  ssh-keygen -Y sign -f <private key> -n eq-crisis-pack <pack file>
The matching public key must be listed in `trusted_signers`. An empty list trusts nobody, so nothing loads.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

SSH_KEYGEN = "/usr/bin/ssh-keygen"
NAMESPACE = "eq-crisis-pack"  # a signature made for any other purpose is refused
SIGNER_ID = "eq-crisis-packs"
TRUSTED_SIGNERS = Path(__file__).with_name("trusted_signers")
TIMEOUT_SECONDS = 10


class SignatureError(ValueError):
    """The pack is not signed by a trusted key, or that could not be established."""


def verify_signature(content: bytes, signature_file: Path, signers_file: Path = TRUSTED_SIGNERS) -> None:
    """Return only if `signature_file` is a trusted signature of exactly `content`. Anything else raises."""
    signature_file, signers_file = Path(signature_file).resolve(), Path(signers_file).resolve()
    if not signature_file.is_file():
        raise SignatureError("the pack has no signature file")
    if not signers_file.is_file():
        raise SignatureError("there is no list of trusted signers")
    command = [SSH_KEYGEN, "-Y", "verify", "-f", str(signers_file), "-I", SIGNER_ID, "-n", NAMESPACE,
               "-s", str(signature_file)]
    try:
        done = subprocess.run(command, input=content, capture_output=True, timeout=TIMEOUT_SECONDS, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        raise SignatureError(f"the signature could not be checked ({type(error).__name__})") from None
    if done.returncode != 0:
        raise SignatureError("the signature is not from a trusted key or the pack was changed")
