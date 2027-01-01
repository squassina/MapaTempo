# Segurança

[English version](SECURITY.md) · **Português (Brasil)**

**Reporte uma vulnerabilidade** pelo [canal privado de comunicação de vulnerabilidades](https://github.com/squassina/MapaTempo/security/advisories/new). Não abra uma issue pública. Apenas a versão mais recente de `master` recebe correções.

## O que saber antes de executar

- Os dados são públicos e o site não possui login. Nunca carregue dados privados na aplicação.
- Perguntas, consultas e respostas da tela Pergunte são armazenadas por 180 dias. Quando um provedor externo de IA é utilizado, esses dados também são enviados à empresa provedora.
- Em produção, cada visitante informa sua própria chave de IA. O servidor não a armazena.
- Limites de requisições por endereço não impedem ataques distribuídos. Configure um serviço como Cloudflare na frente da aplicação antes de divulgar o endereço. O [guia de publicação](docs/PUBLICAR.md#cloudflare) explica como fazer isso.
