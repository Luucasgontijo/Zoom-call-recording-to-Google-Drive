# Configuração de Credenciais

## Arquivos Necessários

### 1. Variáveis de Ambiente (.env)
Copie `.env.example` para `.env` e preencha com suas credenciais:

```bash
cp .env.example .env
```

### 2. Service Account do Google Drive
Copie `config/service-account-key.json.example` para `config/service-account-key.json` e preencha com suas credenciais do Google Cloud:

```bash
cp config/service-account-key.json.example config/service-account-key.json
```

## Como Obter as Credenciais

### Zoom API
1. Acesse https://marketplace.zoom.us/develop/create
2. Crie uma Server-to-Server OAuth app
3. Obtenha: Account ID, Client ID, Client Secret

### Google Drive API
1. Acesse https://console.cloud.google.com/
2. Crie um Service Account
3. Baixe o arquivo JSON das credenciais
4. Ative domain-wide delegation

### Slack
1. Acesse https://api.slack.com/apps
2. Crie um novo app
3. Obtenha o Bot Token ou Webhook URL

## Segurança
- **NUNCA** commite os arquivos de credenciais reais
- Use apenas os arquivos `.example` como template
- Os arquivos reais estão no `.gitignore`