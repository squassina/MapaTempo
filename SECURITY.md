[English](SECURITY.md) · [Português (Brasil)](SECURITY.pt-BR.md)

# Security

**Report a vulnerability** through [private vulnerability reporting](https://github.com/squassina/MapaTempo/security/advisories/new). Do not open a public issue. Only the latest version of `master` gets fixes.

## What to know before you run it

- The data is public, and the site has no login. Never load private data into it.
- Questions, queries and answers from the Ask screen are stored for 180 days. With an outside AI provider, they are also sent to that company.
- In production, each visitor enters their own AI key. The server does not store it.
- Request limits per address do not stop a distributed attack. Put a service such as Cloudflare in front before you share the address. The [publishing guide](docs/PUBLICAR.md#cloudflare) explains how (in Portuguese).
