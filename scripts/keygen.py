from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
import os

def generate_keys():
    # Generate Private Key
    private_key = ed25519.Ed25519PrivateKey.generate()
    
    # Generate Public Key
    public_key = private_key.public_key()
    
    # Ensure keys directory exists
    os.makedirs("keys", exist_ok=True)
    
    # Save Private Key
    with open("keys/private_key.pem", "wb") as f:
        f.write(private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()
        ))
        
    # Save Public Key
    with open("keys/public_key.pem", "wb") as f:
        f.write(public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        ))
        
    print("Keys generated in 'keys/' directory.")

if __name__ == "__main__":
    generate_keys()
