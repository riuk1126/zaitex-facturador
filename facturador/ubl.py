"""Generación del XML UBL 2.1 (Factura 01 / Boleta 03) según formato SUNAT."""
from lxml import etree

NS = {
    None: "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "ds": "http://www.w3.org/2000/09/xmldsig#",
    "ext": "urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2",
}
SIGN_ID = "SignZaitex"


def _q(prefix, tag):
    return "{%s}%s" % (NS[prefix], tag)


def _el(parent, prefix, tag, text=None, **attrs):
    e = etree.SubElement(parent, _q(prefix, tag))
    for k, v in attrs.items():
        e.set(k, str(v))
    if text is not None:
        e.text = str(text)
    return e


def _cbc(parent, tag, text=None, **attrs):
    return _el(parent, "cbc", tag, text, **attrs)


def _cac(parent, tag):
    return _el(parent, "cac", tag)


def _fmt(x):
    return f"{x:.2f}"


def _num(x):
    """Número decimal sin notación científica (máx. 10 decimales, mín. 2)."""
    t = f"{x:.10f}".rstrip("0")
    entero, _, dec = t.partition(".")
    return f"{entero}.{dec.ljust(2, '0')}"


def _tax_scheme(parent, afe):
    from .montos import AFECTACIONES
    a = AFECTACIONES[afe]
    ts = _cac(parent, "TaxScheme")
    _cbc(ts, "ID", a["tributo"])
    _cbc(ts, "Name", a["tnombre"])
    _cbc(ts, "TaxTypeCode", a["tcodigo"])


def construir_xml(emisor, comp, calc, leyenda):
    """emisor: dict de configuración.
    comp: dict con tipo ('01'|'03'), serie, numero, fecha (YYYY-MM-DD), hora,
          moneda, cliente {tipo_doc, num_doc, nombre, direccion}, forma_pago.
    calc: resultado de montos.calcular. Devuelve lxml Element (sin firmar)."""
    mon = comp.get("moneda", "PEN")
    root = etree.Element(_q(None, "Invoice"), nsmap=NS)
    exts = _el(root, "ext", "UBLExtensions")
    ext = _el(exts, "ext", "UBLExtension")
    _el(ext, "ext", "ExtensionContent")

    _cbc(root, "UBLVersionID", "2.1")
    _cbc(root, "CustomizationID", "2.0")
    _cbc(root, "ID", f"{comp['serie']}-{int(comp['numero'])}")
    _cbc(root, "IssueDate", comp["fecha"])
    _cbc(root, "IssueTime", comp["hora"])
    _cbc(root, "InvoiceTypeCode", comp["tipo"], listID="0101")
    _cbc(root, "Note", leyenda, languageLocaleID="1000")
    _cbc(root, "DocumentCurrencyCode", mon)

    # Referencia a la firma
    sig = _cac(root, "Signature")
    _cbc(sig, "ID", SIGN_ID)
    sp = _cac(sig, "SignatoryParty")
    pi = _cac(sp, "PartyIdentification")
    _cbc(pi, "ID", emisor["ruc"])
    pn = _cac(sp, "PartyName")
    _cbc(pn, "Name", emisor["razon_social"])
    dsa = _cac(sig, "DigitalSignatureAttachment")
    er = _cac(dsa, "ExternalReference")
    _cbc(er, "URI", "#" + SIGN_ID)

    # Emisor
    asp = _cac(root, "AccountingSupplierParty")
    party = _cac(asp, "Party")
    pi = _cac(party, "PartyIdentification")
    _cbc(pi, "ID", emisor["ruc"], schemeID="6")
    if emisor.get("nombre_comercial"):
        pn = _cac(party, "PartyName")
        _cbc(pn, "Name", emisor["nombre_comercial"])
    ple = _cac(party, "PartyLegalEntity")
    _cbc(ple, "RegistrationName", emisor["razon_social"])
    ra = _cac(ple, "RegistrationAddress")
    if emisor.get("ubigeo"):
        _cbc(ra, "ID", emisor["ubigeo"])
    _cbc(ra, "AddressTypeCode", emisor.get("cod_local", "0000") or "0000")
    if emisor.get("direccion"):
        al = _cac(ra, "AddressLine")
        _cbc(al, "Line", emisor["direccion"])
    co = _cac(ra, "Country")
    _cbc(co, "IdentificationCode", "PE")

    # Cliente
    cli = comp["cliente"]
    acp = _cac(root, "AccountingCustomerParty")
    party = _cac(acp, "Party")
    pi = _cac(party, "PartyIdentification")
    _cbc(pi, "ID", cli.get("num_doc") or "-", schemeID=cli.get("tipo_doc", "-"))
    ple = _cac(party, "PartyLegalEntity")
    _cbc(ple, "RegistrationName", cli.get("nombre") or "CLIENTES VARIOS")
    if cli.get("direccion"):
        ra = _cac(ple, "RegistrationAddress")
        al = _cac(ra, "AddressLine")
        _cbc(al, "Line", cli["direccion"])

    # Forma de pago (obligatoria en facturas)
    if comp["tipo"] == "01":
        pt = _cac(root, "PaymentTerms")
        _cbc(pt, "ID", "FormaPago")
        _cbc(pt, "PaymentMeansID", "Contado")

    # Totales de impuestos
    tt = _cac(root, "TaxTotal")
    _cbc(tt, "TaxAmount", _fmt(calc["igv"]), currencyID=mon)
    for afe, base, imp in (("10", calc["gravado"], calc["igv"]),
                           ("20", calc["exonerado"], 0),
                           ("30", calc["inafecto"], 0)):
        if base > 0 or (afe == "10" and calc["valor"] == 0):
            st = _cac(tt, "TaxSubtotal")
            _cbc(st, "TaxableAmount", _fmt(base), currencyID=mon)
            _cbc(st, "TaxAmount", _fmt(imp), currencyID=mon)
            tc = _cac(st, "TaxCategory")
            _tax_scheme(tc, afe)

    lmt = _cac(root, "LegalMonetaryTotal")
    _cbc(lmt, "LineExtensionAmount", _fmt(calc["valor"]), currencyID=mon)
    _cbc(lmt, "TaxInclusiveAmount", _fmt(calc["total"]), currencyID=mon)
    _cbc(lmt, "PayableAmount", _fmt(calc["total"]), currencyID=mon)

    # Líneas
    for ln in calc["lineas"]:
        il = _cac(root, "InvoiceLine")
        _cbc(il, "ID", ln["n"])
        _cbc(il, "InvoicedQuantity", _num(ln["cantidad"]), unitCode=ln["unidad"])
        _cbc(il, "LineExtensionAmount", _fmt(ln["valor_venta"]), currencyID=mon)
        pr = _cac(il, "PricingReference")
        acp_ = _cac(pr, "AlternativeConditionPrice")
        _cbc(acp_, "PriceAmount", _fmt(ln["precio"]), currencyID=mon)
        _cbc(acp_, "PriceTypeCode", "01")
        ltt = _cac(il, "TaxTotal")
        _cbc(ltt, "TaxAmount", _fmt(ln["igv"]), currencyID=mon)
        st = _cac(ltt, "TaxSubtotal")
        _cbc(st, "TaxableAmount", _fmt(ln["valor_venta"]), currencyID=mon)
        _cbc(st, "TaxAmount", _fmt(ln["igv"]), currencyID=mon)
        tc = _cac(st, "TaxCategory")
        _cbc(tc, "Percent", "18" if ln["afectacion"] == "10" else "0")
        _cbc(tc, "TaxExemptionReasonCode", ln["afectacion"])
        _tax_scheme(tc, ln["afectacion"])
        item = _cac(il, "Item")
        _cbc(item, "Description", ln["descripcion"])
        sii = _cac(item, "SellersItemIdentification")
        _cbc(sii, "ID", ln["codigo"])
        price = _cac(il, "Price")
        _cbc(price, "PriceAmount", _num(ln["valor_unit"]), currencyID=mon)
    return root
