"""Format-Preserving Encryption for digit strings.

This is a small Feistel-network FPE that encrypts a string of decimal digits
into another string of decimal digits of the same length. It is the
mechanism behind preserving card-number format: the masked card still
*looks* like a card (16 digits, correct BIN, valid Luhn) but encodes no
real account.

Design notes
------------
* It's an unbalanced Feistel network with an HMAC-SHA256 round function.
* For 9 input digits we split 4|5 and alternate, so after an even number of
  rounds the orientation is preserved.
* A per-record tweak (e.g. the card BIN) is mixed into the round function
  so identical middles under different BINs do not produce identical outputs.
* This is **deterministic** — the same (key, tweak, plaintext) always
  produces the same ciphertext, which is what we want for join consistency
  across the masked dataset.

It is *not* certified FF1/FF3-1. For production you would use NIST-compliant
FPE (e.g. the `pyfpe-ff3` library); this implementation is a teaching/demo
construct documented in ``docs/threat_model.md``.
"""
from __future__ import annotations

import hmac
import hashlib


class DigitFPE:
    def __init__(self, key: bytes, rounds: int = 10):
        if rounds % 2 != 0:
            raise ValueError("rounds must be even so orientation is preserved")
        if len(key) < 16:
            raise ValueError("FPE key must be at least 16 bytes")
        self.key = key
        self.rounds = rounds

    # ----- round function ---------------------------------------------------

    def _F(self, round_idx: int, tweak: bytes, side_digits: str, out_len: int) -> int:
        msg = round_idx.to_bytes(2, "big") + len(tweak).to_bytes(2, "big") + tweak + side_digits.encode()
        digest = hmac.new(self.key, msg, hashlib.sha256).digest()
        n = int.from_bytes(digest[:8], "big")
        return n % (10**out_len)

    # ----- public API -------------------------------------------------------

    def encrypt(self, digits: str, tweak: bytes = b"") -> str:
        return self._run(digits, tweak, forward=True)

    def decrypt(self, digits: str, tweak: bytes = b"") -> str:
        return self._run(digits, tweak, forward=False)

    # ----- core -------------------------------------------------------------

    def _run(self, digits: str, tweak: bytes, *, forward: bool) -> str:
        if not digits.isdigit():
            raise ValueError("FPE input must be all digits")
        n = len(digits)
        if n < 2:
            raise ValueError("FPE input must be at least 2 digits long")
        l_len = n // 2
        r_len = n - l_len
        L = digits[:l_len]
        R = digits[l_len:]
        rounds = range(self.rounds) if forward else reversed(range(self.rounds))
        for r in rounds:
            if forward:
                # newL = R; newR = (L + F(r, R, l_len)) mod 10^l_len
                new_L = R
                f = self._F(r, tweak, R, l_len)
                L_int = int(L) if L else 0
                new_R_int = (L_int + f) % (10**l_len)
                new_R = f"{new_R_int:0{l_len}d}"
                # After this swap, sizes are (r_len, l_len).
                L, R = new_L, new_R
                l_len, r_len = r_len, l_len
            else:
                # Invert: given (L', R') after one forward round, recover (L, R):
                #   R = L'
                #   L = (R' - F(r, L', |R'|)) mod 10^|R'|
                # But sizes were swapped after the forward round, so before
                # undoing this round, current (L, R) sizes are (r_len_orig, l_len_orig).
                # The original l_len for this round is the CURRENT r_len.
                orig_l_len = r_len
                R_recovered = L
                f = self._F(r, tweak, L, orig_l_len)
                R_int = int(R) if R else 0
                L_recovered_int = (R_int - f) % (10**orig_l_len)
                L_recovered = f"{L_recovered_int:0{orig_l_len}d}"
                L, R = L_recovered, R_recovered
                l_len, r_len = r_len, l_len
        return L + R
