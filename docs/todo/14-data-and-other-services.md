# 14. Data and other services

## 14.1 Clients for common databases and services (P2, L)

**In short:** real systems often talk to PostgreSQL, MySQL, Redis or S3-style storage. Lychee has its own embedded database but no clients for these.

**Underneath:** each is a wire protocol over TCP, sometimes with TLS. PostgreSQL's protocol is well documented, and Redis's protocol (RESP) is very small. They depend on item 4.5 (plain TCP) and benefit from item 6.5 (typed data mapping).

## 14.2 Email, images, compression, archives (P3, M each)

**In short:** sending email (SMTP), reading and resizing images (PNG, JPEG), gzip and zip files are common needs of websites and systems.

**Underneath:** each is a self-contained module written in Lychee. Deflate is shared by gzip, zip and PNG, so it should come first.

---
