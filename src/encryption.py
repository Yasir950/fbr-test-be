import os
import base64
import hashlib
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

# Get encryption key from .env file
SECRET_KEY = "5VpICzbkl_LVzP5bnMHX6qjNQ0rFrLj8tCgrTjBdgvE="


# Function to derive a fixed 32-byte key from the SECRET_KEY
def get_key():
    return hashlib.sha256(SECRET_KEY.encode()).digest()


# Function to encrypt text
def encrypt(text: str) -> str:
    key = get_key()
    iv = os.urandom(16)  # Generate a random IV (Initialization Vector)
    cipher = AES.new(key, AES.MODE_CBC, iv)  # Use CBC mode for better security
    encrypted_text = cipher.encrypt(pad(text.encode(), AES.block_size))  # Pad input and encrypt
    return base64.urlsafe_b64encode(iv + encrypted_text).decode().rstrip("=")  # URL-safe encoding, remove padding


# Function to decrypt text
def decrypt(encrypted_text: str) -> str:
    key = get_key()
    encrypted_text += "=" * ((4 - len(encrypted_text) % 4) % 4)  # Add padding back for decoding
    encrypted_text = base64.urlsafe_b64decode(encrypted_text)  # Decode Base64 URL-safe
    iv = encrypted_text[:16]  # Extract IV (first 16 bytes)
    cipher = AES.new(key, AES.MODE_CBC, iv)  # Use the extracted IV
    decrypted_text = unpad(cipher.decrypt(encrypted_text[16:]), AES.block_size)  # Decrypt and unpad
    return decrypted_text.decode()
