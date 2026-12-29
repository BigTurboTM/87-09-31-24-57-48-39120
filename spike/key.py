#!/usr/bin/python3
"""Throwaway: put a passkey into the simulated phone. Prints its id and its public key."""
import os, subprocess, sys
private = subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-outform", "DER"], capture_output=True, check=True).stdout
public = subprocess.run(["openssl", "ec", "-inform", "DER", "-pubout", "-outform", "DER"], input=private, capture_output=True, check=True).stdout
def number(major, n): return bytes((major << 5 | n,)) if n < 24 else bytes((major << 5 | 24, n))
def array(data): return number(4, len(data)) + b"".join(number(0, b) for b in data)
name = os.urandom(32); text = open(sys.argv[1], "rb").read()
assert text.count(b"\x66tokens\xa0") == 1
open(sys.argv[1], "wb").write(text.replace(b"\x66tokens\xa0", b"\x66tokens\xa1" + array(name) + array(private)))
print(name.hex(), public.hex())
