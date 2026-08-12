# ClassSync

Aplicação para projetar um PDF pelo notebook e manter automaticamente a página exibida sincronizada nos celulares da turma. O servidor, o PDF e o leitor PDF.js ficam no notebook: depois da instalação, a aula funciona com e sem Internet (em um hotspot/rede local).

## Recursos

- painel do professor para enviar PDF e avançar/voltar páginas;
- página leve para alunos, atualizada em tempo real por WebSocket;
- QR Code com o endereço local da turma;
- PDF.js local (sem CDN) e suporte a PDFs grandes com requisições "Range";
- reconexão automática dos celulares;
- validação básica de arquivos e limite de 200 MB.

## Estrutura

```
classsync/
├── app/                  # FastAPI, rotas, estado e páginas
│   ├── static/           # CSS, JavaScript e PDF.js local
│   └── templates/        # interfaces professor/aluno
├── data/pdfs/            # PDF atual (não versionado)
├── scripts/              # preparação de dependências web
├── requirements.txt
└── README.md
```

## Instalação (uma única vez, com Internet)

Requer Python 3.10+ e `curl`/`unzip`.

```bash
cd classsync
python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements.txt
chmod +x scripts/install_pdfjs.sh
./scripts/install_pdfjs.sh
```

O último comando baixa somente os arquivos do PDF.js para `app/static/vendor/`. Eles são servidos localmente; faça-o antes de ficar offline. Caso a máquina não tenha `curl`, baixe o arquivo `pdfjs-4.10.38-dist.zip` da página de releases do Mozilla PDF.js, extraia a pasta `build` para `app/static/vendor/pdfjs/build`.

## Como usar na aula

1. Crie um hotspot no notebook (ou conecte notebook e celulares ao mesmo roteador), sem necessidade de acesso à Internet.
2. Ative o ambiente virtual, defina uma senha forte e inicie o servidor com o script preparado:

   ```bash
   export CLASSYNC_PASSWORD='use-uma-senha-longa-e-unica' # Windows PowerShell: $env:CLASSYNC_PASSWORD='...'
   ./scripts/start_server.sh
   ```

   O script detecta automaticamente o IP local e inicia o servidor em `0.0.0.0:8000`.

3. Configure o sistema operacional para **estender** a tela para o projetor (não duplicar). No notebook, abra `http://127.0.0.1:8000/`, envie o PDF e use os controles.
4. Clique em **Abrir projetor**, mova a nova janela para a tela do projetor e, nessa janela, clique em **Tela cheia** ou pressione `F`. No painel do notebook, as teclas `←`/`→`, `Page Up`/`Page Down` e espaço também avançam ou recuam os slides, por isso funcionam com apontadores/apresentadores USB.
5. O painel gera um QR Code com o IP local detectado quando ele é aberto em `localhost`; se você o abriu pelo IP do hotspot — por exemplo `http://192.168.137.1:8000/` — usa esse endereço diretamente. Os alunos leem o código e entram em `/aluno`.
6. O professor entra com a senha definida em `CLASSYNC_PASSWORD`. O servidor não inicia sem essa variável, para não expor uma senha padrão na rede.

O painel verifica automaticamente a cada 15 segundos se o notebook tem um endereço de rede local disponível. Essa verificação confirma que há uma interface de rede utilizável pelo servidor; a origem desse endereço (hotspot, Wi-Fi ou cabo) é informada pelo sistema operacional, não pelo navegador.

> Dica: descubra o IP com `ipconfig` (Windows), `ip addr` (Linux) ou Ajustes de Rede (macOS). Libere a porta TCP 8000 no firewall quando ele perguntar. No Windows, marque a rede do hotspot como **Privada**.

## Operação e arquitetura

O navegador do professor envia o PDF por `POST /api/pdf`. O FastAPI o guarda em `data/pdfs/presentation.pdf`, reinicia o estado em página 1 e emite `pdf_updated`. Ao trocar a página, o painel chama `POST /api/page`; o servidor transmite `page_changed` para cada WebSocket conectado. Alunos que entram depois recebem `state` imediatamente, portanto já abrem na página correta.

O estado é intencionalmente mantido em memória. Se o servidor reiniciar, o PDF permanece no disco e a página volta para 1. Os comandos do professor exigem sessão assinada e token CSRF; a tela dos alunos e o PDF permanecem públicos para que os celulares possam acompanhá-los. A aplicação usa HTTP por padrão, portanto em rede não confiável use HTTPS ou uma VPN/rede isolada: senhas, sessão e PDF podem ser interceptados em HTTP.

## Desenvolvimento

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Não use `--reload` durante uma aula: reinícios interrompem momentaneamente os WebSockets.

Para alterar a senha do professor, defina a variável de ambiente `CLASSYNC_PASSWORD` antes de iniciar o servidor. Opcionalmente, defina `CLASSYNC_SESSION_SECRET` com um segredo aleatório persistente para manter as sessões válidas após um reinício planejado.
