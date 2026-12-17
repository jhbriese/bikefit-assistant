"""Selbstsigniertes Zertifikat für den optionalen HTTPS-Betrieb erzeugen.

Benötigt:  pip install cryptography
Danach:    python run.py --https
Hinweis:   Für die Videoaufnahme ist HTTPS NICHT nötig (die iPad-Kamera-App wird verwendet).
"""
import datetime
import ipaddress
import socket
import sys
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run import local_ip  # noqa: E402

out = Path(__file__).resolve().parents[1] / "certs"
out.mkdir(exist_ok=True)
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "BikeFit Assistant")])
ip = local_ip()
san = x509.SubjectAlternativeName([
    x509.DNSName("localhost"), x509.DNSName(socket.gethostname()),
    x509.IPAddress(ipaddress.ip_address("127.0.0.1")), x509.IPAddress(ipaddress.ip_address(ip)),
])
now = datetime.datetime.now(datetime.timezone.utc)
cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now)
        .not_valid_after(now + datetime.timedelta(days=825)).add_extension(san, critical=False)
        .sign(key, hashes.SHA256()))
(out / "key.pem").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))
(out / "cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
print(f"Zertifikat erstellt in {out} (gültig für localhost und {ip})")
