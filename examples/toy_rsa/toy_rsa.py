"""Toy RSA: generate a tiny key, encrypt a message, then break it by factoring n.

Companion code for the post "Bitcoin's Quantum Crash: Why I'm Not Afraid of
AI, Quantum Computers or FUD" on
https://www.danielcejudo.com. Educational only: real RSA uses 2048+ bit keys,
padding (OAEP) and a vetted library such as `cryptography`. Never roll your own.

Run:  python toy_rsa.py
"""

from __future__ import annotations

import math
import secrets
import time
from dataclasses import dataclass

PUBLIC_EXPONENT = 65537  # The standard choice in real-world RSA


class ToyRSAError(Exception):
    """Raised when a key cannot be built or a message does not fit the key."""


@dataclass(frozen=True)
class KeyPair:
    n: int  # public modulus (p * q)
    e: int  # public exponent
    d: int  # private exponent (the secret)


def is_probable_prime(candidate: int, rounds: int = 20) -> bool:
    """Miller-Rabin primality test: fast and good enough for a demo."""
    if candidate < 2:
        return False
    for small in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29):
        if candidate % small == 0:
            return candidate == small
    d, r = candidate - 1, 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(rounds):
        a = secrets.randbelow(candidate - 3) + 2
        x = pow(a, d, candidate)
        if x in (1, candidate - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, candidate)
            if x == candidate - 1:
                break
        else:
            return False
    return True


def random_prime(bits: int) -> int:
    """Return a random prime with exactly `bits` bits."""
    if bits < 8:
        raise ToyRSAError("Use at least 8 bits per prime.")
    while True:
        # Force the top bit (exact size) and the bottom bit (odd number)
        candidate = secrets.randbits(bits) | (1 << (bits - 1)) | 1
        if is_probable_prime(candidate):
            return candidate


def generate_keypair(modulus_bits: int) -> KeyPair:
    """Build an RSA key whose modulus n has roughly `modulus_bits` bits."""
    half = modulus_bits // 2
    while True:
        p, q = random_prime(half), random_prime(half)
        phi = (p - 1) * (q - 1)
        if p != q and math.gcd(PUBLIC_EXPONENT, phi) == 1:
            d = pow(PUBLIC_EXPONENT, -1, phi)  # modular inverse (Python 3.8+)
            return KeyPair(n=p * q, e=PUBLIC_EXPONENT, d=d)


def encrypt(message: int, n: int, e: int) -> int:
    if not 0 <= message < n:
        raise ToyRSAError("Message must be a number smaller than n.")
    return pow(message, e, n)


def decrypt(ciphertext: int, n: int, d: int) -> int:
    return pow(ciphertext, d, n)


def pollard_rho(n: int) -> int:
    """Find a non-trivial factor of n (Pollard's rho, Brent's variant)."""
    if n % 2 == 0:
        return 2
    while True:
        y, c, m = secrets.randbelow(n - 1) + 1, secrets.randbelow(n - 1) + 1, 128
        g, r, q = 1, 1, 1
        x = ys = y
        while g == 1:
            x = y
            for _ in range(r):
                y = (y * y + c) % n
            k = 0
            while k < r and g == 1:
                ys = y
                for _ in range(min(m, r - k)):
                    y = (y * y + c) % n
                    q = q * abs(x - y) % n
                g = math.gcd(q, n)
                k += m
            r *= 2
        if g == n:  # unlucky round: backtrack one step at a time
            g = 1
            while g == 1:
                ys = (ys * ys + c) % n
                g = math.gcd(abs(x - ys), n)
        if g != n:
            return g


def break_key(n: int, e: int) -> int:
    """Attacker's view: only (n, e) is public. Factor n and rebuild d."""
    p = pollard_rho(n)
    q = n // p
    phi = (p - 1) * (q - 1)
    return pow(e, -1, phi)


def main() -> None:
    secret_message = int.from_bytes(b"hi", "big")
    print(f"{'bits of n':>10} | {'time to factor':>15} | recovered?")
    print("-" * 42)
    for bits in (32, 48, 64, 80, 96):
        key = generate_keypair(bits)
        ciphertext = encrypt(secret_message, key.n, key.e)

        start = time.perf_counter()
        stolen_d = break_key(key.n, key.e)
        elapsed = time.perf_counter() - start

        recovered = decrypt(ciphertext, key.n, stolen_d) == secret_message
        print(f"{bits:>10} | {elapsed:>13.4f} s | {recovered}")


if __name__ == "__main__":
    main()
