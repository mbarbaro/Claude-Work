"""
One-time setup: generate an RSA key pair for Epic Backend Services auth.

Run once before setting up your Epic developer app:
    python generate_keys.py

Outputs:
    private_key.pem  — keep secret, gitignored, referenced in .env
    Prints the public key as JWK JSON to paste into the Epic developer portal
"""

import json
import base64
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization


def int_to_base64url(n):
    length = (n.bit_length() + 7) // 8
    return base64.urlsafe_b64encode(n.to_bytes(length, 'big')).rstrip(b'=').decode()


def main():
    print("Generating 2048-bit RSA key pair...\n")

    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )

    # Save private key
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    )
    with open('private_key.pem', 'wb') as f:
        f.write(private_pem)
    print("private_key.pem saved (keep this secret, never commit it)\n")

    # Build JWK from public key numbers
    pub = private_key.public_key()
    pub_numbers = pub.public_key().public_numbers() if hasattr(pub, 'public_key') else pub.public_numbers()

    jwk = {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS384",
        "n": int_to_base64url(pub_numbers.n),
        "e": int_to_base64url(pub_numbers.e),
    }

    print("=" * 60)
    print("Public Key (JWK) — paste this into Epic developer portal")
    print("App → Public Keys → Add Public Key")
    print("=" * 60)
    print(json.dumps(jwk, indent=2))
    print("=" * 60)


if __name__ == '__main__':
    main()
