*&---------------------------------------------------------------------*
*& Report ZRE_RECHNUNG_AN_API
*&---------------------------------------------------------------------*
*& Liest eine SAP-Faktura (VBRK/VBRP) und uebergibt sie an das
*& Python-Rechnungssystem (FastAPI). Das System erzeugt daraus
*& PDF + ZUGFeRD/XRechnung, prueft sie und verschickt die Mail.
*&
*& Ablauf:
*&   1. Faktura lesen            VBRK (Kopf) + VBRP (Positionen)
*&   2. Kunde suchen             GET  /customers?q=<Debitor>
*&   3. Produkte zuordnen        GET  /products   (SKU = SAP-Materialnummer)
*&   4. Rechnung anlegen         POST /invoices
*&   5. Verarbeiten + senden     POST /invoices/{id}/process
*&   6. Ergebnis anzeigen        Rechnungsnummer + Status
*&
*& Voraussetzungen (Basis):
*&   - Release ab 7.40 (Inline-Deklarationen), Klasse /UI2/CL_JSON vorhanden
*&   - Der Server ist vom SAP-System aus erreichbar (Firewall, ggf. SM59/STRUST)
*&
*& HINWEIS: Beispielcode. Er wurde NICHT in einem
*& SAP-System ausgefuehrt (kein Systemzugang); Syntax nach bestem Wissen.
*&---------------------------------------------------------------------*
REPORT zre_rechnung_an_api.

PARAMETERS:
  p_vbeln TYPE vbrk-vbeln OBLIGATORY,                          " Fakturanummer
  p_url   TYPE string LOWER CASE DEFAULT 'http://rechnung.intern:8000',
  p_send  AS CHECKBOX DEFAULT 'X'.                             " gleich verarbeiten + senden

TYPES:
  BEGIN OF ty_item,                                            " = InvoiceItemCreate in der API
    product_id TYPE i,
    quantity   TYPE string,                                    " Dezimalzahl als Text, z.B. "12.5"
  END OF ty_item,
  ty_items TYPE STANDARD TABLE OF ty_item WITH EMPTY KEY,
  BEGIN OF ty_invoice_create,                                  " = InvoiceCreate in der API
    customer_id   TYPE i,
    delivery_date TYPE string,                                 " ISO-Datum JJJJ-MM-TT
    items         TYPE ty_items,
  END OF ty_invoice_create,
  BEGIN OF ty_ref,                                             " nur die Felder, die wir brauchen
    id              TYPE i,
    customer_number TYPE string,
    sku             TYPE string,
  END OF ty_ref,
  ty_refs TYPE STANDARD TABLE OF ty_ref WITH EMPTY KEY,
  BEGIN OF ty_invoice_read,
    id             TYPE i,
    invoice_number TYPE string,
    status         TYPE string,
    gross_total    TYPE string,
  END OF ty_invoice_read.

CLASS lcl_api DEFINITION.
  PUBLIC SECTION.
    METHODS constructor IMPORTING iv_base TYPE string.
    "! Ruft die API auf und liefert den Antworttext. Bei HTTP-Fehlern: Fehlermeldung mit dem Text der API.
    METHODS call
      IMPORTING iv_method      TYPE string
                iv_path        TYPE string
                iv_body        TYPE string OPTIONAL
      RETURNING VALUE(rv_json) TYPE string.
  PRIVATE SECTION.
    DATA mv_base TYPE string.
ENDCLASS.

CLASS lcl_api IMPLEMENTATION.
  METHOD constructor.
    mv_base = iv_base.
  ENDMETHOD.

  METHOD call.
    DATA lo_http TYPE REF TO if_http_client.
    cl_http_client=>create_by_url( EXPORTING url    = mv_base && iv_path
                                   IMPORTING client = lo_http
                                   EXCEPTIONS OTHERS = 1 ).
    IF sy-subrc <> 0.
      MESSAGE |Verbindung zu { mv_base } nicht moeglich| TYPE 'E'.
    ENDIF.

    lo_http->request->set_method( iv_method ).
    lo_http->request->set_header_field( name = 'Accept' value = 'application/json' ).
    IF iv_body IS NOT INITIAL.
      lo_http->request->set_content_type( 'application/json; charset=utf-8' ).
      lo_http->request->set_cdata( iv_body ).
    ENDIF.

    lo_http->send( EXCEPTIONS OTHERS = 1 ).
    IF sy-subrc = 0.
      lo_http->receive( EXCEPTIONS OTHERS = 1 ).
    ENDIF.
    IF sy-subrc <> 0.
      lo_http->close( ).
      MESSAGE |{ iv_method } { iv_path }: keine Antwort vom Server| TYPE 'E'.
    ENDIF.

    lo_http->response->get_status( IMPORTING code = DATA(lv_code) ).
    rv_json = lo_http->response->get_cdata( ).
    lo_http->close( ).

    IF lv_code >= 400.                                         " z.B. 409, 422, 502 -> Text der API zeigen
      MESSAGE |{ iv_method } { iv_path }: HTTP { lv_code } { rv_json }| TYPE 'E'.
    ENDIF.
  ENDMETHOD.
ENDCLASS.

START-OF-SELECTION.
  DATA(lo_api) = NEW lcl_api( p_url ).

  " 1. Faktura lesen ------------------------------------------------------
  SELECT SINGLE vbeln, kunag, fkdat FROM vbrk
    WHERE vbeln = @p_vbeln
    INTO @DATA(ls_vbrk).
  IF sy-subrc <> 0.
    MESSAGE |Faktura { p_vbeln } nicht gefunden| TYPE 'E'.
  ENDIF.

  SELECT posnr, matnr, fkimg FROM vbrp
    WHERE vbeln = @p_vbeln
    ORDER BY posnr
    INTO TABLE @DATA(lt_vbrp).

  " 2. Kunde in der API suchen (Debitor = customer_number) --------------
  DATA lt_customers TYPE ty_refs.
  DATA(lv_kunnr) = |{ ls_vbrk-kunag ALPHA = OUT }|.            " 0000001001 -> 1001
  /ui2/cl_json=>deserialize(
    EXPORTING json        = lo_api->call( iv_method = 'GET' iv_path = |/customers?q={ lv_kunnr }| )
              pretty_name = /ui2/cl_json=>pretty_mode-low_case
    CHANGING  data        = lt_customers ).
  " Beispiel-Konvention: Debitor 1001 -> Kundennummer K-1001
  DATA(lv_customer_number) = |K-{ lv_kunnr }|.
  READ TABLE lt_customers INTO DATA(ls_customer) WITH KEY customer_number = lv_customer_number.
  IF sy-subrc <> 0.
    MESSAGE |Kunde { lv_customer_number } ist im Rechnungssystem nicht angelegt| TYPE 'E'.
  ENDIF.

  " 3. Produkte zuordnen (SKU = Materialnummer) ---------------------------
  DATA lt_products TYPE ty_refs.
  /ui2/cl_json=>deserialize(
    EXPORTING json        = lo_api->call( iv_method = 'GET' iv_path = '/products' )
              pretty_name = /ui2/cl_json=>pretty_mode-low_case
    CHANGING  data        = lt_products ).

  DATA(ls_create) = VALUE ty_invoice_create(
    customer_id   = ls_customer-id
    delivery_date = |{ ls_vbrk-fkdat+0(4) }-{ ls_vbrk-fkdat+4(2) }-{ ls_vbrk-fkdat+6(2) }| ).

  LOOP AT lt_vbrp INTO DATA(ls_vbrp).
    DATA(lv_sku) = |{ ls_vbrp-matnr ALPHA = OUT }|.
    READ TABLE lt_products INTO DATA(ls_product) WITH KEY sku = lv_sku.
    IF sy-subrc <> 0.
      MESSAGE |Material { lv_sku } (Pos. { ls_vbrp-posnr }) fehlt im Rechnungssystem| TYPE 'E'.
    ENDIF.
    DATA(lv_qty) = condense( CONV string( ls_vbrp-fkimg ) ).   " "12.500" - Punkt als Dezimaltrenner
    APPEND VALUE #( product_id = ls_product-id quantity = lv_qty ) TO ls_create-items.
  ENDLOOP.

  " 4. Rechnung anlegen ---------------------------------------------------
  DATA ls_invoice TYPE ty_invoice_read.
  /ui2/cl_json=>deserialize(
    EXPORTING json        = lo_api->call(
                              iv_method = 'POST'
                              iv_path   = '/invoices'
                              iv_body   = /ui2/cl_json=>serialize(
                                            data        = ls_create
                                            pretty_name = /ui2/cl_json=>pretty_mode-low_case ) )
              pretty_name = /ui2/cl_json=>pretty_mode-low_case
    CHANGING  data        = ls_invoice ).
  WRITE: / |Entwurf { ls_invoice-id } angelegt, Brutto { ls_invoice-gross_total } EUR|.

  " 5. Verarbeiten: Nummer -> PDF -> E-Rechnung -> Pruefung -> Mail -------
  IF p_send = abap_true.
    /ui2/cl_json=>deserialize(
      EXPORTING json        = lo_api->call( iv_method = 'POST' iv_path = |/invoices/{ ls_invoice-id }/process| )
                pretty_name = /ui2/cl_json=>pretty_mode-low_case
      CHANGING  data        = ls_invoice ).
  ENDIF.

  " 6. Ergebnis -----------------------------------------------------------
  WRITE: / |Faktura { p_vbeln } -> Rechnung { ls_invoice-invoice_number } | &&
           |Status { ls_invoice-status }|.
  " Ausbaustufe: Rechnungsnummer in einer Z-Tabelle zur Faktura speichern
  " und den Status spaeter per GET /invoices/{id} abgleichen.
