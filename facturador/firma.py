"""Firma digital XMLDSig (enveloped) para comprobantes SUNAT, usando un
certificado .pfx/.p12 (por ejemplo, el Certificado Digital Tributario gratuito)."""
import base64
import hashlib

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.serialization import pkcs12
from lxml import etree

from .ubl import NS, SIGN_ID

DS = NS["ds"]
C14N = "http://www.w3.org/TR/2001/REC-xml-c14n-20010315"
ENVELOPED = "http://www.w3.org/2000/09/xmldsig#enveloped-signature"
RSA_SHA1 = "http://www.w3.org/2000/09/xmldsig#rsa-sha1"
SHA1 = "http://www.w3.org/2000/09/xmldsig#sha1"


class ErrorCertificado(Exception):
    pass


def cargar_certificado(ruta_pfx, clave):
    try:
        with open(ruta_pfx, "rb") as f:
            data = f.read()
        key, cert, _ = pkcs12.load_key_and_certificates(
            data, clave.encode() if clave else None)
    except FileNotFoundError:
        raise ErrorCertificado("No se encontró el archivo del certificado.")
    except ValueError:
        raise ErrorCertificado("La contraseña del certificado no es correcta o el archivo está dañado.")
    if key is None or cert is None:
        raise ErrorCertificado("El certificado no contiene la llave privada.")
    return key, cert


def _ds(parent, tag, text=None, **attrs):
    e = etree.SubElement(parent, "{%s}%s" % (DS, tag))
    for k, v in attrs.items():
        e.set(k, v)
    if text is not None:
        e.text = text
    return e


def _c14n(el):
    return etree.tostring(el, method="c14n", exclusive=False, with_comments=False)


def firmar(root, key, cert):
    """Firma el documento en su lugar. Devuelve el DigestValue (hash que va en el PDF)."""
    contenedor = root.find(".//{%s}ExtensionContent" % NS["ext"])
    for hijo in list(contenedor):
        contenedor.remove(hijo)

    # 1) Digest del documento sin la firma (transformación enveloped)
    digest = base64.b64encode(hashlib.sha1(_c14n(root)).digest()).decode()

    # 2) Estructura de la firma
    sig = _ds(contenedor, "Signature", Id=SIGN_ID)
    si = _ds(sig, "SignedInfo")
    _ds(si, "CanonicalizationMethod", Algorithm=C14N)
    _ds(si, "SignatureMethod", Algorithm=RSA_SHA1)
    ref = _ds(si, "Reference", URI="")
    trs = _ds(ref, "Transforms")
    _ds(trs, "Transform", Algorithm=ENVELOPED)
    _ds(ref, "DigestMethod", Algorithm=SHA1)
    _ds(ref, "DigestValue", digest)
    sv = _ds(sig, "SignatureValue")
    ki = _ds(sig, "KeyInfo")
    x5 = _ds(ki, "X509Data")
    der = cert.public_bytes(serialization.Encoding.DER)
    _ds(x5, "X509Certificate", base64.b64encode(der).decode())

    # 3) Firma del SignedInfo canonicalizado (en contexto del documento)
    firma = key.sign(_c14n(si), padding.PKCS1v15(), hashes.SHA1())
    sv.text = base64.b64encode(firma).decode()
    return digest


def verificar(xml_bytes):
    """Verifica una firma generada por este módulo (útil para pruebas)."""
    from cryptography import x509
    root = etree.fromstring(xml_bytes)
    sig = root.find(".//{%s}Signature" % DS)
    si = sig.find("{%s}SignedInfo" % DS)
    digest_xml = si.find(".//{%s}DigestValue" % DS).text
    sv = base64.b64decode(sig.find("{%s}SignatureValue" % DS).text)
    cert = x509.load_der_x509_certificate(base64.b64decode(
        sig.find(".//{%s}X509Certificate" % DS).text))
    cert.public_key().verify(sv, _c14n(si), padding.PKCS1v15(), hashes.SHA1())
    padre = sig.getparent()
    padre.remove(sig)
    digest = base64.b64encode(hashlib.sha1(_c14n(root)).digest()).decode()
    return digest == digest_xml
