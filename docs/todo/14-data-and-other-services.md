# 14. Data and other services

The order and the reasons are in [LIBRARIES.md](../LIBRARIES.md).

## 14.2 Mail with a real provider (P2, S)

**In short:** `std/mail` was tested against false servers only. Missing: messages sent through a real service, and a look at whether they arrive and are not taken for spam (DKIM, SPF). It needs an account and a domain name.

## 14.3 Language models with a real provider (P2, S)

**In short:** `std/ai` speaks both forms of request, tested against false providers that also answer wrongly. Missing: one run against a paid service of each form, and one against a model on this machine.

## 14.4 PDF (P3, M)

**In short:** what offices send and want back. Number 12 of the list; spreadsheets are done, and were read and written against openpyxl and XlsxWriter, not yet with files saved by Excel or LibreOffice.
